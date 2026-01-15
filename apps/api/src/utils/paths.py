from __future__ import annotations

from typing import Iterable


HIDDEN_PATH_COMPONENTS: tuple[str, ...] = ("_memory",)


def is_hidden_path(path: str | None, *, hidden_components: Iterable[str] = HIDDEN_PATH_COMPONENTS) -> bool:
    """Return True if path should be hidden from the frontend.

    Rules:
    - Hide when the first path component is in `hidden_components`.
    - Also hide if any hidden component appears as an intermediate directory.

    Examples:
    - "_memory/a.txt" -> True
    - "/_memory/a.txt" -> True
    - "foo/_memory/a.txt" -> True
    """
    if not path:
        return False

    normalized = str(path).lstrip("/")

    for comp in hidden_components:
        comp = str(comp).strip("/")
        if not comp:
            continue
        if normalized == comp or normalized.startswith(f"{comp}/"):
            return True
        if f"/{comp}/" in normalized:
            return True

    return False
