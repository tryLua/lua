#!/usr/bin/env python3
"""Inspect the real model input for a project/job.

This is a debug script to answer: "what exactly are we sending to the model?"
It queries the DB for a real projectId and (optionally) a jobId, builds the same
message list the agent receives, and prints message counts + previews.

Usage:
  cd apps/api
  source .venv/bin/activate
  python scripts/inspect_model_input.py --project-id <PROJECT_ID>
  python scripts/inspect_model_input.py --project-id <PROJECT_ID> --dump --max-chars 600
  python scripts/inspect_model_input.py --project-id <PROJECT_ID> --job-id <JOB_ID>

Notes:
- Requires DATABASE_URL (same as your API) in environment or apps/api/.env.
- Does NOT run the agent. It only builds the input messages.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import AIMessage, HumanMessage

# Allow running from repo root.
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from src.database.client import db  # noqa: E402
from src.functions.model_input import build_user_messages  # noqa: E402


def _load_dotenv_files() -> None:
    try:
        from dotenv import load_dotenv
    except Exception:
        return

    repo_root = Path(__file__).resolve().parents[3]
    api_root = Path(__file__).resolve().parents[1]

    candidates = [
        Path.cwd() / ".env",
        api_root / ".env",
        repo_root / ".env",
    ]

    for p in candidates:
        if p.exists() and p.is_file():
            load_dotenv(dotenv_path=str(p), override=False)


def _extract_dependency_names_from_requirements(text: str) -> List[str]:
    if not text:
        return []
    names: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-r") or line.startswith("--requirement"):
            continue
        if line.startswith("-"):
            continue
        base = line.split(";")[0].strip()
        for sep in ["==", ">=", "<=", "~=", "!=", ">", "<"]:
            if sep in base:
                base = base.split(sep)[0].strip()
                break
        if base:
            names.append(base)

    seen = set()
    out: List[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _extract_dependency_names_from_package_json(text: str) -> List[str]:
    if not text:
        return []
    try:
        data = json.loads(text)
        deps = data.get("dependencies") or {}
        dev_deps = data.get("devDependencies") or {}
        names = list(deps.keys()) + list(dev_deps.keys())

        seen = set()
        out: List[str] = []
        for n in names:
            if n and n not in seen:
                seen.add(n)
                out.append(n)
        return out
    except Exception:
        return []


def _safe_json(obj: Any) -> Any:
    if isinstance(obj, str):
        try:
            return json.loads(obj)
        except Exception:
            return None
    return obj


@dataclass
class BuiltInput:
    user_id: str
    project_id: str
    job_id: Optional[str]
    conversation_history: List[Dict[str, Any]]
    selected_components: List[Dict[str, Any]]
    project_context: Dict[str, Any]


async def _load_latest_job(project_id: str) -> Optional[Any]:
    return await db.job.find_first(
        where={"projectId": project_id},
        order={"createdAt": "desc"},
    )


async def _enrich_selected_components(user_id: str, raw_selected: Any) -> List[Dict[str, Any]]:
    if not isinstance(raw_selected, list):
        return []

    enriched: List[Dict[str, Any]] = []
    for raw in raw_selected[:20]:
        comp_id = raw.get("id") if isinstance(raw, dict) else None
        if not comp_id:
            continue

        # Only allow components the user has actually saved.
        link = await db.user_components.find_first(where={"userId": user_id, "componentId": comp_id})
        if not link:
            continue

        comp = await db.component.find_unique(where={"id": comp_id})
        if not comp:
            continue

        structure = _safe_json(getattr(comp, "structureJson", None)) or {}
        offline_html = ""
        if isinstance(structure, dict):
            offline_html = str(structure.get("offlineHtml") or "")

        enriched.append(
            {
                "id": comp.id,
                "variantName": comp.variantName,
                "category": str(comp.category) if comp.category is not None else None,
                "layout": str(comp.layout) if comp.layout is not None else None,
                "style": str(comp.style) if comp.style is not None else None,
                "theme": str(comp.theme) if comp.theme is not None else None,
                "visualDensity": str(comp.visualDensity) if comp.visualDensity is not None else None,
                "description": comp.description,
                "tags": comp.tags or [],
                "reactCode": comp.reactCode,
                "offlineHtml": offline_html,
            }
        )

    return enriched


async def build_real_model_input(
    *,
    project_id: str,
    job_id: Optional[str],
) -> BuiltInput:
    project = await db.project.find_unique(where={"id": project_id})
    if not project:
        raise RuntimeError(f"Project not found: {project_id}")

    user_id = project.userId

    job = None
    if job_id:
        job = await db.job.find_unique(where={"id": job_id})
        if not job:
            raise RuntimeError(f"Job not found: {job_id}")
    else:
        job = await _load_latest_job(project_id)

    conversation_history = []
    raw_selected = []
    picked_job_id = None
    if job:
        picked_job_id = job.id
        if isinstance(job.conversationHistory, list):
            conversation_history = job.conversationHistory
        if isinstance(job.selectedComponents, list):
            raw_selected = job.selectedComponents

    selected_components = await _enrich_selected_components(user_id, raw_selected)

    project_context: Dict[str, Any] = {}

    # Recent user library components (saved) via join table.
    try:
        rows = await db.query_raw(
            'SELECT c."id", c."category", c."layout", c."style", c."theme", c."variantName", '
            'c."visualDensity", c."description", c."reactCode", c."structureJson" '
            'FROM "user_components" uc '
            'JOIN "components" c ON c."id" = uc."componentId" '
            'WHERE uc."userId" = $1 '
            'ORDER BY uc."savedAt" DESC '
            'LIMIT 5',
            user_id,
        )

        recent_components: List[Dict[str, Any]] = []
        for row in rows or []:
            structure = row.get("structureJson")
            if isinstance(structure, str):
                structure = _safe_json(structure) or {}
            offline_html = ""
            if isinstance(structure, dict):
                offline_html = str(structure.get("offlineHtml") or "")

            recent_components.append(
                {
                    "id": row.get("id"),
                    "variantName": row.get("variantName"),
                    "category": row.get("category"),
                    "layout": row.get("layout"),
                    "style": row.get("style"),
                    "theme": row.get("theme"),
                    "visualDensity": row.get("visualDensity"),
                    "description": row.get("description"),
                    "reactCode": row.get("reactCode") or "",
                    "offlineHtml": offline_html,
                }
            )

        if recent_components:
            project_context["recent_user_components"] = recent_components
    except Exception:
        # Best-effort context only; failures here should not prevent inspection from running.
        pass

    # Project file names
    try:
        files = await db.projectfile.find_many(
            where={"projectId": project_id},
            order={"updatedAt": "desc"},
            take=200,
        )
        project_context["project_files"] = [f.path for f in (files or []) if getattr(f, "path", None)]
    except Exception:
        # Best-effort context only; failures here should not prevent inspection from running.
        pass

    # Recent edited files (content)
    try:
        recent_file_rows = await db.projectfile.find_many(
            where={"projectId": project_id},
            order={"updatedAt": "desc"},
            take=25,
        )

        recent_files: List[Dict[str, Any]] = []
        for row in recent_file_rows or []:
            path = getattr(row, "path", "") or ""
            if not path:
                continue
            lower = path.lower()
            if lower.startswith(".env") or "/.env" in lower:
                continue
            if "secret" in lower or "credentials" in lower:
                continue
            if lower.startswith("node_modules/") or "/node_modules/" in lower:
                continue

            recent_files.append({"path": path, "content": getattr(row, "content", "") or ""})
            if len(recent_files) >= 5:
                break

        if recent_files:
            project_context["recent_files"] = recent_files
    except Exception:
        # Best-effort context only; failures here should not prevent inspection from running.
        pass

    # Recent project component files (heuristic: paths under components/)
    try:
        rows = await db.query_raw(
            'SELECT pf."path", pf."content" '
            'FROM "project_file" pf '
            'WHERE pf."projectId" = $1 '
            'AND (pf."path" ILIKE $2 OR pf."path" ILIKE $3) '
            'ORDER BY pf."updatedAt" DESC '
            'LIMIT 10',
            project_id,
            '%/components/%',
            'components/%',
        )

        component_files: List[Dict[str, Any]] = []
        for row in rows or []:
            path = str(row.get("path") or "").strip()
            if not path:
                continue
            lower = path.lower()
            if not (lower.endswith(".tsx") or lower.endswith(".jsx") or lower.endswith(".ts") or lower.endswith(".js")):
                continue
            if lower.startswith("node_modules/") or "/node_modules/" in lower:
                continue
            if lower.startswith(".env") or "/.env" in lower:
                continue

            component_files.append({"path": path, "content": row.get("content") or ""})
            if len(component_files) >= 5:
                break

        if component_files:
            project_context["recent_project_component_files"] = component_files
    except Exception:
        # Best-effort context only; failures here should not prevent inspection from running.
        pass

    # Dependency names
    try:
        manifest_rows = await db.projectfile.find_many(
            where={"projectId": project_id, "path": {"in": ["package.json", "requirements.txt", "pyproject.toml"]}},
        )

        dep_names: List[str] = []
        for row in manifest_rows or []:
            path = getattr(row, "path", "")
            content = getattr(row, "content", "") or ""
            if path == "requirements.txt":
                dep_names.extend(_extract_dependency_names_from_requirements(content))
            elif path == "package.json":
                dep_names.extend(_extract_dependency_names_from_package_json(content))
            elif path == "pyproject.toml":
                if content:
                    dep_names.append("pyproject.toml (present)")

        seen = set()
        deduped: List[str] = []
        for n in dep_names:
            if n and n not in seen:
                seen.add(n)
                deduped.append(n)

        if deduped:
            project_context["dependency_names"] = deduped
    except Exception:
        # Best-effort context only; failures here should not prevent inspection from running.
        pass

    return BuiltInput(
        user_id=user_id,
        project_id=project_id,
        job_id=picked_job_id,
        conversation_history=conversation_history,
        selected_components=selected_components,
        project_context=project_context,
    )


def _starts_with(messages: List[Any], prefix: str) -> int:
    c = 0
    for m in messages:
        if isinstance(m, HumanMessage):
            txt = str(getattr(m, "content", "") or "")
            if txt.startswith(prefix):
                c += 1
    return c


def _count_types(messages: List[Any]) -> Tuple[int, int, int]:
    total = len(messages)
    human = sum(1 for m in messages if isinstance(m, HumanMessage))
    ai = sum(1 for m in messages if isinstance(m, AIMessage))
    return total, human, ai


async def main_async(args: argparse.Namespace) -> None:
    _load_dotenv_files()

    if not os.getenv("DATABASE_URL"):
        raise RuntimeError(
            "DATABASE_URL is not set. Put it in apps/api/.env or export it in your shell."
        )

    await db.connect()
    try:
        built = await build_real_model_input(project_id=args.project_id, job_id=args.job_id)

        messages = build_user_messages(
            prompt=args.prompt,
            conversation_history=built.conversation_history,
            selected_components=built.selected_components,
            project_context=built.project_context,
            chunk_size=args.chunk_size,
        )

        total, human, ai = _count_types(messages)

        recent_user = _starts_with(messages, "RECENT USER COMPONENT")
        recent_proj_comp = _starts_with(messages, "RECENT PROJECT COMPONENT FILE")
        selected = _starts_with(messages, "USER SELECTED COMPONENT")
        proj_ctx = _starts_with(messages, "PROJECT CONTEXT")
        recent_files = _starts_with(messages, "RECENTLY EDITED FILE")

        print("\n=== Model Input Inspection ===")
        print(f"project_id: {built.project_id}")
        print(f"user_id:    {built.user_id}")
        print(f"job_id:     {built.job_id or '—'}")
        print(f"chunk_size: {args.chunk_size}")
        print(
            f"messages: total={total} human={human} ai={ai} "
            f"recent_user_components={recent_user} recent_project_component_files={recent_proj_comp} "
            f"selected_components={selected} project_context={proj_ctx} recent_files={recent_files}"
        )

        print("\n--- Context Snapshot ---")
        print(
            "project_context keys: "
            + ", ".join(sorted([k for k in built.project_context.keys()]))
        )
        print(
            f"conversation_history turns: {len(built.conversation_history)} | "
            f"selected_components enriched: {len(built.selected_components)}"
        )

        if args.dump:
            max_chars = max(80, int(args.max_chars))
            print("\n--- Message Preview (truncated) ---")
            for i, m in enumerate(messages, start=1):
                role = "human" if isinstance(m, HumanMessage) else "ai" if isinstance(m, AIMessage) else "other"
                txt = str(getattr(m, "content", "") or "")
                has_fence = "```" in txt
                length = len(txt)
                snippet = txt if len(txt) <= max_chars else txt[: max_chars - 3] + "..."
                first_line = snippet.splitlines()[0] if snippet else ""
                print(f"{i:02d}. {role} len={length} fenced={has_fence}: {first_line}")

    finally:
        await db.disconnect()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--project-id", required=True)
    p.add_argument("--job-id", default=None)
    p.add_argument("--prompt", default="[inspect] build model input")
    p.add_argument("--dump", action="store_true")
    p.add_argument("--max-chars", default="500")
    p.add_argument(
        "--chunk-size",
        type=int,
        default=20000,
        help="Chunk size for model input blocks; set 0 to disable chunking.",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
