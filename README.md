# 🌙 Lua - AI Web Builder

Lua is an AI-powered web application builder that learns from real websites and generates production-ready React components.

## 📁 Project Structure

```
lua/
├── apps/
│   ├── web/          # Frontend (React Router + Vite)
│   ├── api/          # Backend (Python FastAPI + LangChain)
│   └── extension/    # Chrome Extension (Captures websites)
└── README.md
```

## 🚀 Quick Start

### 1. Backend (API)

```bash
cd apps/api
pip install -r requirements.txt
python -m src.server
```

### 2. Frontend (Web)

```bash
cd apps/web
npm install
npm run dev
```

### 3. Chrome Extension

1. Open Chrome → `chrome://extensions/`
2. Enable "Developer mode"
3. Click "Load unpacked" → Select `apps/extension`

## 🛠️ Tech Stack

| Component | Technology                                       |
| --------- | ------------------------------------------------ |
| Frontend  | React, TypeScript, Tailwind CSS, React Router v7 |
| Backend   | Python, FastAPI, LangChain, Gemini 2.5           |
| Database  | PostgreSQL + pgvector                            |
| Sandbox   | E2B (isolated execution)                         |
| Auth      | Better Auth                                      |

## 📖 How It Works

1. **Capture** - Chrome extension captures websites (design tokens + components)
2. **Process** - AI extracts structured data and generates descriptions
3. **Embed** - Descriptions are embedded for semantic search
4. **Generate** - AI agent searches library and generates new components

## 📄 License

MIT
