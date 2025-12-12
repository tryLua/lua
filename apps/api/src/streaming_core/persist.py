import hashlib
import json
from typing import Any, Dict, List, Optional


def _content_hash(activity_type: str, activity_content: Any) -> str:
    payload = json.dumps(
        {"type": activity_type, "content": activity_content},
        sort_keys=True,
        default=str,
    )
    return hashlib.md5(payload.encode()).hexdigest()


async def upsert_latest_todos_activity(*, db: Any, message_id: str, todos: List[Dict[str, Any]]) -> None:
    """One row per message: `type='todo', key='latest'`."""
    await db.activity.upsert(
        where={
            "messageId_type_key": {
                "messageId": message_id,
                "type": "todo",
                "key": "latest",
            }
        },
        data={
            "create": {
                "messageId": message_id,
                "type": "todo",
                "key": "latest",
                # Prisma Json column accepts dicts; avoid double-encoding strings.
                "content": {"todos": todos},
            },
            "update": {
                "content": {"todos": todos},
            },
        },
    )


async def upsert_activity_by_hash(
    *,
    db: Any,
    message_id: str,
    activity_type: str,
    activity_content: Dict[str, Any],
) -> str:
    """Many rows per message: key is hash(type+content). Returns key."""
    key = _content_hash(activity_type, activity_content)
    await db.activity.upsert(
        where={
            "messageId_type_key": {
                "messageId": message_id,
                "type": activity_type,
                "key": key,
            }
        },
        data={
            "create": {
                "messageId": message_id,
                "type": activity_type,
                "key": key,
                "content": activity_content,
            },
            "update": {
                "content": activity_content,
            },
        },
    )
    return key


async def upsert_internal_file_op_activity(
    *,
    db: Any,
    message_id: str,
    file_path: str,
    created_at: Optional[Any],
    modified_at: Optional[Any],
) -> None:
    key = hashlib.md5(f"{file_path}:{created_at}:{modified_at}".encode()).hexdigest()
    await db.activity.upsert(
        where={
            "messageId_type_key": {
                "messageId": message_id,
                "type": "internal_tool",
                "key": key,
            }
        },
        data={
            "create": {
                "messageId": message_id,
                "type": "internal_tool",
                "key": key,
                "content": {
                    "tool": "deepagent_file",
                    "path": file_path,
                    "created_at": created_at,
                    "modified_at": modified_at,
                },
            },
            "update": {
                "content": {
                    "tool": "deepagent_file",
                    "path": file_path,
                    "created_at": created_at,
                    "modified_at": modified_at,
                }
            },
        },
    )


async def upsert_project_files(*, db: Any, project_id: str, files: List[Dict[str, Any]]) -> Dict[str, int]:
    """Upsert many project files. Returns counts."""
    persisted = 0
    failed = 0

    for f in files:
        path = f.get("path")
        content = f.get("content")

        if not path:
            failed += 1
            continue
        if content is None:
            failed += 1
            continue

        try:
            await db.projectfile.upsert(
                where={
                    "projectId_path": {
                        "projectId": project_id,
                        "path": path,
                    }
                },
                data={
                    "create": {
                        "projectId": project_id,
                        "path": path,
                        "content": content,
                    },
                    "update": {
                        "content": content,
                    },
                },
            )
            persisted += 1
        except Exception:
            failed += 1
            continue

    return {"persisted": persisted, "failed": failed}
