"""Quick manual test for reference-image uploads.

This script:
1) Optionally creates a new project via POST /api/projects
2) Creates a generation job via POST /api/jobs with up to 2 reference images

It uses built-in urllib (no extra deps).

Usage:
  python apps/api/scripts/test_reference_images_job.py \
    --base-url http://localhost:8000 \
    --token "$LUNA_AUTH_TOKEN" \
    --user-id "usr_..." \
    --prompt "Recreate this UI" \
    --image /path/to/ref1.png \
    --image /path/to/ref2.jpg

Notes:
- Auth: pass a valid session token as --token (sent as Bearer token).
- You must provide --user-id because the API requires it for /api/projects.
- The API enforces max 2 images and 5MB per image.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ApiResponse:
    status: int
    headers: Dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8"))


def _request_json(
    *,
    method: str,
    url: str,
    token: str,
    payload: Optional[Dict[str, Any]] = None,
) -> ApiResponse:
    data = None
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
            return ApiResponse(
                status=getattr(resp, "status", 200),
                headers={k.lower(): v for k, v in resp.headers.items()},
                body=body,
            )
    except urllib.error.HTTPError as e:
        body = e.read() if hasattr(e, "read") else b""
        raise RuntimeError(
            f"HTTP {e.code} for {method} {url}: {body.decode('utf-8', errors='replace')}"
        ) from e


def _file_to_data_url(path: Path) -> Dict[str, str]:
    if not path.exists() or not path.is_file():
        raise ValueError(f"Image file not found: {path}")

    mime, _ = mimetypes.guess_type(str(path))
    if not mime or not mime.startswith("image/"):
        # Default to png when unknown (backend only checks data:image/ prefix)
        mime = "image/png"

    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return {"data_url": f"data:{mime};base64,{b64}", "name": path.name}


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Create a job with reference images")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--token", default=os.environ.get("LUNA_AUTH_TOKEN"))
    parser.add_argument("--user-id", required=True)
    parser.add_argument("--project-id")
    parser.add_argument("--project-name", default="Reference Images Test")
    parser.add_argument("--prompt", default="Use the reference image(s) to recreate the layout as closely as possible.")
    parser.add_argument("--image", action="append", default=[])

    args = parser.parse_args(argv)

    if not args.token:
        raise SystemExit("Missing --token (or env LUNA_AUTH_TOKEN)")

    images: List[str] = list(args.image or [])
    if not images:
        raise SystemExit("Provide at least one --image path")
    if len(images) > 2:
        raise SystemExit("Max 2 images allowed")

    base = args.base_url.rstrip("/")

    project_id = args.project_id
    if not project_id:
        project_resp = _request_json(
            method="POST",
            url=f"{base}/api/projects",
            token=args.token,
            payload={
                "user_id": args.user_id,
                "name": args.project_name,
                "description": "Created by test_reference_images_job.py",
            },
        )
        project = project_resp.json()
        project_id = project.get("id")
        if not project_id:
            raise RuntimeError(f"Unexpected /api/projects response: {project}")
        print(f"Created project: {project_id}")

    reference_images = [_file_to_data_url(Path(p)) for p in images]

    job_resp = _request_json(
        method="POST",
        url=f"{base}/api/jobs",
        token=args.token,
        payload={
            "project_id": project_id,
            "prompt": args.prompt,
            "conversation_history": [],
            "selected_components": [],
            "reference_images": reference_images,
        },
    )

    job = job_resp.json()
    job_id = job.get("job_id")
    if not job_id:
        raise RuntimeError(f"Unexpected /api/jobs response: {job}")

    print(f"Created job: {job_id}")
    print(f"Stream: {base}/api/jobs/{job_id}/stream")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
