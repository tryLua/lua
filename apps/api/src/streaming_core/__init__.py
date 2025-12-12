"""Core, hardened streaming + persistence logic.

This package is intended to be the single place that knows how to:
- interpret agent stream chunks
- normalize/validate tool events (todos, file ops)
- persist audit events and project files

Keep the public API small; prefer adding new helpers here rather than
re-implementing logic in callers.
"""

from .extract import (
    extract_text_from_model_messages,
    extract_tool_calls_from_model_messages,
    ensure_serialized_model_messages,
    normalize_todo_items,
)
from .persist import (
    upsert_latest_todos_activity,
    upsert_activity_by_hash,
    upsert_project_files,
    upsert_internal_file_op_activity,
)

__all__ = [
    "ensure_serialized_model_messages",
    "extract_text_from_model_messages",
    "extract_tool_calls_from_model_messages",
    "normalize_todo_items",
    "upsert_latest_todos_activity",
    "upsert_activity_by_hash",
    "upsert_project_files",
    "upsert_internal_file_op_activity",
]
