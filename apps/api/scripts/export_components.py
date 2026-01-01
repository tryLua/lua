#!/usr/bin/env python3
"""Export component(s) from DB to local files.

Usage:
  cd apps/api
  python scripts/export_components.py --component-id <ID> [--component-id <ID> ...]

Outputs:
  apps/api/exports/components/<id>/component.json
  apps/api/exports/components/<id>/component.tsx          (from reactCode)
  apps/api/exports/components/<id>/offline.html          (from structureJson.offlineHtml when present)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

# Allow running from repo root.
API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from src.database.client import db  # noqa: E402


def _load_dotenv_files() -> None:
    try:
        from dotenv import load_dotenv
    except Exception:
        return

    repo_root = Path(__file__).resolve().parents[3]
    api_root = Path(__file__).resolve().parents[1]

    for p in [Path.cwd() / ".env", api_root / ".env", repo_root / ".env"]:
        if p.exists() and p.is_file():
            load_dotenv(dotenv_path=str(p), override=False)


def _safe_json(obj: Any) -> Optional[Dict[str, Any]]:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    if isinstance(obj, str):
        try:
            val = json.loads(obj)
            return val if isinstance(val, dict) else None
        except Exception:
            return None
    return None


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )


async def export_component(component_id: str, out_dir: Path) -> None:
    comp = await db.component.find_unique(where={"id": component_id})
    if not comp:
        raise RuntimeError(f"Component not found: {component_id}")

    model_dump = comp.model_dump() if hasattr(comp, "model_dump") else dict(comp)

    structure = _safe_json(getattr(comp, "structureJson", None))
    offline_html = ""
    if structure and isinstance(structure, dict):
        offline_html = str(structure.get("offlineHtml") or "")

    react_code = str(getattr(comp, "reactCode", "") or "")

    _write_json(out_dir / "component.json", model_dump)

    if react_code.strip():
        _write_text(out_dir / "component.tsx", react_code)

    if offline_html.strip():
        _write_text(out_dir / "offline.html", offline_html)


async def main_async(args: argparse.Namespace) -> None:
    _load_dotenv_files()

    if not os.getenv("DATABASE_URL"):
        raise RuntimeError(
            "DATABASE_URL is not set. Put it in apps/api/.env or export it in your shell."
        )

    out_root = Path(__file__).resolve().parents[1] / "exports" / "components"

    await db.connect()
    try:
        for cid in args.component_id:
            out_dir = out_root / cid
            await export_component(cid, out_dir)
            print(f"Exported {cid} -> {out_dir}")
    finally:
        await db.disconnect()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--component-id", action="append", required=True)
    return p.parse_args()


def main() -> None:
    asyncio.run(main_async(parse_args()))


if __name__ == "__main__":
    main()
