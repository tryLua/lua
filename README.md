<h1 align="center">🌙 Lua</h1>

<p align="center"><strong>The AI that learns design from real websites.</strong></p>

<p align="center">
  Capture a design you love, and Lua builds you a production-ready React landing page in its style.
  <br />
  <a href="https://trylua.com"><strong>trylua.com →</strong></a>
</p>

---

## What Lua is

Lua is an AI web builder. You describe the site you want, and it generates a real, editable React
landing page you can preview and ship. What makes the output good is where the design comes from:
instead of a fixed set of templates, Lua works from a library of real websites that have been
captured, taken apart, and turned into reusable React components.

## How it's different

Most AI builders generate from a handful of built-in templates, so everything they make tends to
look the same. Lua learns from real designs.

- A Chrome extension captures the design tokens, layout, and components of any live website.
- Captured pages are converted into clean React + Tailwind components and stored in a searchable
  library.
- When you ask for a page, the build agent searches that library for relevant designs and uses them
  as reference — real patterns from real sites, not a generic template.

The result is a page that reflects the design language you pointed it at, and that you can keep
editing afterward.

## How it works

The product is a pipeline: capture a design, generate a page from it, then refine it in the editor.

```mermaid
flowchart LR
    A[Chrome extension<br/>captures a real site] --> B[Clone agent converts<br/>HTML to React components]
    B --> C[(Component library<br/>embedded for search)]
    D[You describe<br/>the page you want] --> E[Build agent searches<br/>the library + generates]
    C --> E
    E --> F[Runs in an E2B sandbox<br/>streamed live to the editor]
    F --> G[You refine in the<br/>web editor & preview]
```

1. **Capture** — The extension extracts design tokens and components from any page you visit. A
   Playwright-based scraper does the same at scale to build the library.
2. **Learn** — A clone agent converts captured HTML into React + Tailwind + shadcn components and
   stores them. Components, design systems, and templates are embedded so the build agent can search
   them semantically.
3. **Generate** — The build agent (LangChain / LangGraph on Gemini) plans the page, pulls relevant
   designs from the library, and writes the code inside an isolated E2B sandbox. Progress streams to
   the editor over SSE.
4. **Refine** — The web editor shows a live preview alongside a Monaco code editor and a chat panel,
   so you can iterate on the result and edit files directly.

## Monorepo layout

```
lua/
├── apps/
│   ├── web/          # Frontend — React Router v7 + Vite editor and preview
│   ├── api/          # Backend — FastAPI + LangChain agents, generation, streaming
│   └── extension/    # Chrome extension — captures design tokens and components
└── docs/             # Architecture and engineering notes
```

Notable pieces:

- `apps/api/src/agent` — the build agent (`core.py`) and the clone agent (`clone_agent.py`).
- `apps/api/src/tools/retrieval.py` — semantic search over the captured component library.
- `apps/api/src/streaming_core` / `apps/web/app/components/editor/streaming` — the streaming
  contract between backend and editor (see `docs/streaming-core.md`).
- `apps/api/src/sandbox` — E2B sandbox management for running generated code.

## Stack

| Layer      | Technology                                                                 |
| ---------- | -------------------------------------------------------------------------- |
| Frontend   | React 19, TypeScript, React Router v7, Vite, Tailwind CSS, Zustand, Monaco |
| Backend    | Python, FastAPI, LangChain, LangGraph, deepagents                          |
| Models     | Google Gemini (via `langchain-google-genai` / Vertex AI)                   |
| Sandbox    | E2B (isolated code execution)                                              |
| Data       | PostgreSQL + Prisma, Redis, Google Cloud Storage                           |
| Auth       | Better Auth                                                                |
| Capture    | Chrome Extension (Manifest V3) + Playwright scraper                        |
| Ops        | Langfuse tracing, PostHog analytics, Dodo Payments                         |

## Local development

Lua runs as three parts: the API, the web editor, and the Chrome extension. Full setup for each
lives in `apps/api/README.md` and `apps/web/README.md`.

### 1. Backend (API)

```bash
cd apps/api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # set DATABASE_URL, GEMINI_API_KEY, E2B_API_KEY, ...
prisma generate
prisma migrate deploy

python main.py --serve      # http://localhost:8000
```

### 2. Frontend (Web)

```bash
cd apps/web
npm install

cp .env.example .env        # set VITE_LUA_ENGINE_URL, BETTER_AUTH_SECRET, DATABASE_URL
npm run dev                 # http://localhost:5173
```

### 3. Chrome extension

1. Open Chrome and go to `chrome://extensions/`.
2. Enable **Developer mode**.
3. Click **Load unpacked** and select `apps/extension`.

The extension is configured to talk to the web app at `http://localhost:5173`.

## License

MIT

---

<p align="center">
  Built by <a href="https://mugilans.in">Lua Labs</a> · <a href="https://trylua.com">trylua.com</a>
</p>
