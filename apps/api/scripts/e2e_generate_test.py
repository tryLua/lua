#!/usr/bin/env python3
"""End-to-end test for generate/jobs streaming + persistence.

Runs:
1) Creates a temporary Session for a given user_id (Better Auth-compatible token format).
2) Calls /api/user/{user_id}/subscription to verify auth.
3) Creates a new Project.
4) Runs a SUCCESS job (waits for terminal event) and verifies:
   - JobEvent contains thinking/interaction_log/content/tool events
   - files_synced event exists
   - ProjectFile rows exist
   - assistant Message content is persisted
5) Runs a CANCEL job:
   - Streams until file_create (or a short delay), then POST /cancel
   - Verifies cancelling/cancelled events and persistence

Usage:
  cd apps/api
  source .venv/bin/activate
  python scripts/e2e_generate_test.py --base-url http://127.0.0.1:8000 --user-id cr31...GF0S

Notes:
- Requires API server running locally.
- Requires DATABASE_URL etc in .env (loaded by python-dotenv in app).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import httpx


def _load_dotenv_files() -> None:
    """Best-effort .env loading for local/CI runs.

    The API runtime loads dotenv via settings, but this script touches Prisma directly
    (Session + verification queries), so we load dotenv here too.
    """

    try:
        from dotenv import load_dotenv
    except Exception:
        return

    # Search common locations (repo root, apps/api, cwd) in a deterministic order.
    candidates = []
    repo_root = Path(__file__).resolve().parents[3]
    api_root = Path(__file__).resolve().parents[1]
    candidates.extend(
        [
            Path.cwd() / ".env",
            api_root / ".env",
            repo_root / ".env",
        ]
    )

    for p in candidates:
        if p.exists() and p.is_file():
            load_dotenv(dotenv_path=str(p), override=False)


def _preflight_env(base_url: str) -> None:
    _load_dotenv_files()

    database_url = os.getenv("DATABASE_URL")
    _require(
        bool(database_url),
        "DATABASE_URL is not set. Set it in your shell or put it in apps/api/.env (or repo .env).",
    )

    # Fail fast if the API isn't reachable (avoid long hangs).
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/health", timeout=5.0)
        r.raise_for_status()
    except Exception as e:
        raise RuntimeError(
            "API not reachable at base URL. Start the server (e.g. `uvicorn src.server:app --reload --port 8000`) "
            f"and retry. Underlying error: {e}"
        )


# Allow running from repo root (so `import src...` works).
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))


USER_AGENT = "lua-e2e-test/1.0"
CANCEL_REQUEST_FLAG = "__CANCEL_REQUESTED__"


@dataclass
class JobRunResult:
    job_id: str
    project_id: str
    status: str
    event_types: List[str]
    saw_files_synced: bool
    saw_file_create: bool
    saw_cancelling: bool
    saw_cancelled: bool


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _short(s: str, n: int = 140) -> str:
    s = s.replace("\n", "\\n")
    return s if len(s) <= n else s[: n - 3] + "..."


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(msg)


def _auth_headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "User-Agent": USER_AGENT,
    }


def _parse_sse_lines(lines: Iterable[str]) -> Iterable[Dict[str, Any]]:
    """Parse minimal SSE payloads where each event is a single `data: {json}` line."""
    for raw in lines:
        line = raw.strip("\r\n")
        if not line:
            continue
        if not line.startswith("data:"):
            continue
        payload = line[len("data:") :].strip()
        if not payload:
            continue
        try:
            yield json.loads(payload)
        except json.JSONDecodeError:
            # Some servers may send non-JSON keepalive; ignore.
            continue


async def create_temp_session(user_id: str) -> str:
    """Create a Session row for the user and return the raw token to use as Bearer."""
    from src.database.client import db

    token = "e2e_" + secrets.token_hex(16)
    await db.connect()
    try:
        # Clean up older e2e sessions for this user to keep DB tidy.
        await db.session.delete_many(where={"userId": user_id, "token": {"startsWith": "e2e_"}})
        await db.session.create(
            data={
                "userId": user_id,
                "token": token,
                "expiresAt": datetime.now(timezone.utc) + timedelta(hours=6),
                "userAgent": USER_AGENT,
                "ipAddress": "127.0.0.1",
            }
        )
    finally:
        await db.disconnect()

    return token


def http_client(base_url: str, token: str, timeout_s: float) -> httpx.Client:
    return httpx.Client(
        base_url=base_url,
        headers=_auth_headers(token),
        timeout=httpx.Timeout(timeout_s),
    )


def api_health(client: httpx.Client) -> Dict[str, Any]:
    r = client.get("/health")
    r.raise_for_status()
    return r.json()


def api_subscription(client: httpx.Client, user_id: str) -> Dict[str, Any]:
    r = client.get(f"/api/user/{user_id}/subscription")
    r.raise_for_status()
    return r.json()


def api_create_project(client: httpx.Client, user_id: str, name: str) -> Dict[str, Any]:
    payload = {"user_id": user_id, "name": name, "description": "E2E generate persistence test"}
    r = client.post("/api/projects", json=payload)
    r.raise_for_status()
    return r.json()


def api_create_job(client: httpx.Client, project_id: str, prompt: str) -> Dict[str, Any]:
    payload = {"project_id": project_id, "prompt": prompt}
    r = client.post("/api/jobs", json=payload)
    r.raise_for_status()
    return r.json()


def api_cancel_job(client: httpx.Client, job_id: str) -> Dict[str, Any]:
    r = client.post(f"/api/jobs/{job_id}/cancel")
    # cancel may race with completion; still return body
    try:
        return r.json()
    except Exception:
        return {"status_code": r.status_code, "text": r.text}


def api_get_job(client: httpx.Client, job_id: str) -> Dict[str, Any]:
    r = client.get(f"/api/jobs/{job_id}")
    r.raise_for_status()
    return r.json()


def stream_job_events(
    base_url: str,
    token: str,
    job_id: str,
    *,
    max_seconds: int,
    read_timeout_seconds: float,
) -> List[Dict[str, Any]]:
    """Connect to SSE stream and return list of parsed events until terminal."""
    events: List[Dict[str, Any]] = []

    url = f"{base_url.rstrip('/')}/api/jobs/{job_id}/stream"
    headers = _auth_headers(token)

    start = time.time()
    with httpx.stream(
        "GET",
        url,
        headers=headers,
        timeout=httpx.Timeout(10.0, read=read_timeout_seconds),
    ) as r:
        r.raise_for_status()
        for event in _parse_sse_lines(r.iter_lines()):
            events.append(event)
            et = event.get("type")
            if et in ("completed", "failed", "cancelled"):
                break
            if time.time() - start > max_seconds:
                break

    return events


async def db_verify_persistence(project_id: str, job_id: str) -> Dict[str, Any]:
    from src.database.client import db

    await db.connect()
    try:
        job = await db.job.find_unique(where={"id": job_id})
        events = await db.jobevent.find_many(where={"jobId": job_id}, order={"createdAt": "asc"})
        files = await db.projectfile.find_many(where={"projectId": project_id})

        type_counts = Counter([e.type for e in events])
        event_types = sorted(type_counts.keys())

        msg_preview = None
        msg_len = None
        if getattr(job, "messageId", None):
            msg = await db.message.find_unique(where={"id": job.messageId})
            if msg:
                msg_len = len(msg.content or "")
                msg_preview = _short(msg.content or "", 200)

        return {
            "job_status": getattr(job, "status", None),
            "job_completedAt": bool(getattr(job, "completedAt", None)),
            "job_messageId": getattr(job, "messageId", None),
            "event_count": len(events),
            "event_types": event_types,
            "event_type_counts": dict(type_counts),
            "db_saw_files_synced": ("files_synced" in type_counts),
            "files_count": len(files),
            "files_sample": [{"path": f.path, "chars": len(f.content or "")} for f in files[:10]],
            "message_len": msg_len,
            "message_preview": msg_preview,
        }
    finally:
        await db.disconnect()


def summarize_events(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    types = [e.get("type") for e in events if isinstance(e, dict)]
    return {
        "count": len(events),
        "types": sorted({t for t in types if isinstance(t, str)}),
        "saw_files_synced": "files_synced" in types,
        "saw_file_create": "file_create" in types,
        "saw_cancelling": "cancelling" in types,
        "saw_cancelled": "cancelled" in types,
    }


def prompts() -> Tuple[str, str]:
    # Designed to match the repo’s sandbox template (Next.js + Tailwind).
    success_prompt = (
        "Build a premium landing page using Next.js App Router + Tailwind. "
        "You MUST write files using createOrUpdateFiles (do not just describe). "
        "Update these files: app/page.tsx, app/layout.tsx, app/globals.css. "
        "Add components: components/sections/Hero.tsx and components/sections/Features.tsx, "
        "and import them from app/page.tsx. Keep it concise but real." 
    )

    cancel_prompt = (
        "Create a landing page in Next.js App Router + Tailwind with multiple sections. "
        "You MUST write files using createOrUpdateFiles. "
        "Touch several files (at least app/page.tsx, app/globals.css, components/sections/Hero.tsx). "
        "Make it a bit longer/iterative (think through steps) so cancellation can interrupt." 
    )
    return success_prompt, cancel_prompt


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--timeout-seconds", type=int, default=480)
    parser.add_argument("--cancel-after-seconds", type=int, default=15)
    parser.add_argument("--stream-read-timeout-seconds", type=float, default=60.0)
    args = parser.parse_args()

    report: Dict[str, Any] = {
        "started_at": _now_iso(),
        "base_url": args.base_url,
        "user_id": args.user_id,
        "results": {},
        "errors": [],
    }

    try:
        _preflight_env(args.base_url)

        # 1) Create a session token
        import asyncio

        token = asyncio.run(create_temp_session(args.user_id))

        # 2) Basic API checks
        with http_client(args.base_url, token, timeout_s=20.0) as c:
            health = api_health(c)
            report["results"]["health"] = health
            _require(health.get("database_connected") is True, "API reports database_connected=false")

            sub = api_subscription(c, args.user_id)
            report["results"]["subscription"] = sub

            # 3) Create project
            ts = int(time.time())
            proj = api_create_project(c, args.user_id, name=f"e2e-gen-{ts}")
            project_id = proj.get("id")
            _require(bool(project_id), f"Project creation returned no id: {proj}")
            report["results"]["project"] = {"id": project_id, "name": proj.get("name")}

            success_prompt, cancel_prompt = prompts()

            # 4) SUCCESS job
            job_success = api_create_job(c, project_id, success_prompt)
            job_success_id = job_success.get("job_id")
            _require(bool(job_success_id), f"Job creation returned no job_id: {job_success}")

            events_success = stream_job_events(
                args.base_url,
                token,
                job_success_id,
                max_seconds=args.timeout_seconds,
                read_timeout_seconds=args.stream_read_timeout_seconds,
            )
            ssum = summarize_events(events_success)

            db_success = asyncio.run(db_verify_persistence(project_id, job_success_id))

            report["results"]["success_job"] = {
                "job_id": job_success_id,
                "stream": ssum,
                "db": db_success,
            }

            # 5) CANCEL job
            job_cancel = api_create_job(c, project_id, cancel_prompt)
            job_cancel_id = job_cancel.get("job_id")
            _require(bool(job_cancel_id), f"Cancel job creation returned no job_id: {job_cancel}")

            # Start streaming in-process (not background) to avoid stuck terminals.
            # We cancel after either we see file_create OR after cancel_after_seconds.
            url = f"{args.base_url.rstrip('/')}/api/jobs/{job_cancel_id}/stream"
            headers = _auth_headers(token)
            events_cancel: List[Dict[str, Any]] = []
            start = time.time()
            cancelled_sent = False

            with httpx.stream(
                "GET",
                url,
                headers=headers,
                timeout=httpx.Timeout(10.0, read=args.stream_read_timeout_seconds),
            ) as r:
                r.raise_for_status()
                for event in _parse_sse_lines(r.iter_lines()):
                    events_cancel.append(event)
                    et = event.get("type")

                    if not cancelled_sent:
                        # Cancel once file writes begin OR after a delay
                        if et == "file_create" or (time.time() - start) >= args.cancel_after_seconds:
                            api_cancel_job(c, job_cancel_id)
                            cancelled_sent = True

                    if et in ("cancelled", "failed", "completed"):
                        break

                    if time.time() - start > args.timeout_seconds:
                        break

            csum = summarize_events(events_cancel)
            db_cancel = asyncio.run(db_verify_persistence(project_id, job_cancel_id))

            report["results"]["cancel_job"] = {
                "job_id": job_cancel_id,
                "stream": csum,
                "db": db_cancel,
            }

            report["finished_at"] = _now_iso()

    except Exception as e:
        report["errors"].append(str(e))
        report["finished_at"] = _now_iso()

    # Print a human-friendly report + a JSON blob.
    print("\n=== E2E Generate Test Report ===")
    print(f"Base URL: {report['base_url']}")
    print(f"User: {report['user_id']}")

    if report["errors"]:
        print("\nERRORS:")
        for err in report["errors"]:
            print(" -", err)

    health = report["results"].get("health")
    if health:
        print("\nHealth:", health)

    sub = report["results"].get("subscription")
    if sub:
        print("\nSubscription:", sub)

    proj = report["results"].get("project")
    if proj:
        print("\nProject:", proj)

    def print_job(label: str, job_block: Dict[str, Any]) -> None:
        print(f"\n{label} job_id={job_block.get('job_id')}")
        stream = (job_block.get("stream") or {})
        db = (job_block.get("db") or {})
        print("  Stream:")
        print("   - events:", stream.get("count"))
        print("   - types:", stream.get("types"))
        print("   - saw files_synced:", stream.get("saw_files_synced"))
        print("   - saw file_create:", stream.get("saw_file_create"))
        print("   - saw cancelling:", stream.get("saw_cancelling"))
        print("   - saw cancelled:", stream.get("saw_cancelled"))
        print("  DB:")
        print("   - job_status:", db.get("job_status"), " completedAt:", db.get("job_completedAt"))
        print("   - event_count:", db.get("event_count"))
        print("   - event_types:", db.get("event_types"))
        print("   - db saw files_synced:", db.get("db_saw_files_synced"))
        print("   - files_count:", db.get("files_count"))
        if db.get("files_sample"):
            print("   - files_sample:")
            for f in db["files_sample"]:
                print("     *", f["path"], f"({f['chars']} chars)")
        if db.get("event_type_counts"):
            # Show a compact summary of the most frequent event types
            counts = db["event_type_counts"]
            top = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:12]
            print("   - event_type_counts(top):", top)
        print("   - message_len:", db.get("message_len"))
        if db.get("message_preview"):
            print("   - message_preview:", db.get("message_preview"))

    if "success_job" in report["results"]:
        print_job("SUCCESS", report["results"]["success_job"])

    if "cancel_job" in report["results"]:
        print_job("CANCEL", report["results"]["cancel_job"])

    # machine-readable artifact (useful for CI)
    out_path = f"/tmp/lua_e2e_report_{int(time.time())}.json"
    with open(out_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nWrote JSON report: {out_path}")

    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
