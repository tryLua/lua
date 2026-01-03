# Streaming Core (Do Not Break)

This repo’s most fragile/critical path is:

1) Agent streams events (`interaction_log`, `tools`, etc.)
2) Backend persists: `Message`, `Activity`, `ProjectFile`
3) Backend streams SSE to the web editor
4) Frontend parses SSE and updates UI (files + todos)

To keep this reliable, we treat it as a **contract** and implement it in two small protected libraries:

- Backend: `apps/api/src/streaming_core/*`
- Frontend: `apps/web/app/components/editor/streaming/*`

## Event contract (high-level)

- `sandbox_url`: `{ url, sandbox_id, is_new }`
- `tools`: may include `{ todos, files, messages }`
  - `todos`: list of items with `{ content, status }` (status normalized)
- `interaction_log`: `{ model: { messages: [...] } }`
  - Extract tool calls from **all** model messages
  - Supported tool formats:
    - `tool_calls: [{ name, args, ... }]`
    - legacy `additional_kwargs.function_call`

## Persistence rules

- Todos:
  - exactly one row per assistant message:
    - `Activity(type='todo', key='latest')`
  - content shape: `{ todos: [...] }`

- Tool calls & audit:
  - many rows per assistant message:
    - `Activity(type in {'tool_call','internal_tool'}, key=<hash>)`

- Project files:
  - upserted by `(projectId, path)` from `createOrUpdateFiles`.

## Where logic lives

Backend:
- Extract/normalize: `apps/api/src/streaming_core/extract.py`
- Persist: `apps/api/src/streaming_core/persist.py`

Frontend:
- Normalize todos + text extraction: `apps/web/app/components/editor/streaming/parse-events.ts`

## How to change safely

1) Update the contract docs here first.
2) Update backend `streaming_core/*` helpers.
3) Update frontend `streaming/*` parser.
4) Add/update fixtures and tests.
5) Only then wire new behavior into `generate.py` / `use-chat.ts`.

## Quick checks

Backend tests:
```bash
cd apps/api
python3 -m unittest discover -s src/streaming_core/tests -p 'test_*.py'
```

Frontend typecheck:
```bash
cd apps/web
npm run typecheck
```

python -m uvicorn src.server:app --reload --host 0.0.0.0 --port 8000