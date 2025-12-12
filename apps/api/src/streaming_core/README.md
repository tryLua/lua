# streaming_core

This folder is the **locked-down core** for:
- interpreting agent stream events (`interaction_log`, `tools`, etc.)
- extracting tool calls & todo updates
- persisting Activities + ProjectFiles in a stable way

## Public API

Backend callers should use helpers from:
- `src/streaming_core/extract.py`
- `src/streaming_core/persist.py`

Keep `generate.py` as orchestration only.

## Rules (do not break)

- Always extract tool calls from **all** model messages.
- Todos: exactly **one** Activity row per assistant message (`type='todo', key='latest'`).
- Tool calls + file ops: **many** Activity rows per assistant message, keyed by hash.
- Never store todos/files/tool calls in ad-hoc formats; use the helpers here.
