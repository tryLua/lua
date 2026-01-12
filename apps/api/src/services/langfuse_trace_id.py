import hashlib
import re

_TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def is_valid_langfuse_trace_id(trace_id: str | None) -> bool:
    return bool(trace_id and _TRACE_ID_RE.fullmatch(trace_id))


def make_langfuse_trace_id(namespace: str, entity_id: str) -> str:
    """Create a deterministic Langfuse trace ID.

    Langfuse v3 expects trace IDs to be 32 lowercase hex chars.
    We derive a stable 32-hex value from a namespace + entity id.
    """
    seed = f"{namespace}:{entity_id}".encode("utf-8")
    return hashlib.md5(seed).hexdigest()
