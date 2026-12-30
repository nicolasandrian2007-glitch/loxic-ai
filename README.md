# LOXIC.AI

A local-first desktop workspace that helps students research and write academic
documents, using several cooperating AI agents. Early development: see
[docs/PLAN.md](docs/PLAN.md) for what works and what comes next.

## Install it

`desktop/README.md` explains how the Windows installer is built. The installed app needs no Python or
Node.js. It keeps its own projects, apart from those of `start.bat` below.

## Run it as a developer

Needs Windows, [Python 3.13](https://www.python.org/downloads/) and [Node.js](https://nodejs.org/).

Double-click `start.bat`, or run `.\start.bat` in a terminal. The first run installs
the packages, then the app opens at http://127.0.0.1:5173. Press Ctrl+C to stop.

Search, tidying and questions need [Ollama](https://ollama.com/download) and two models, about 4 GB
together. The page "Model AI" downloads them, or in a terminal:

```powershell
ollama pull qwen3-embedding:0.6b   # search
ollama pull qwen3.5:4b             # tidying files, questions, guidelines, drafts
```

To keep models on another drive, set the user environment variable `OLLAMA_MODELS` to a
folder there before installing Ollama. After the download, everything works without internet,
except finding papers and checking references, which use Crossref, OpenAlex and DOAJ.

**Online AI is optional and off.** Under "Model AI" you can save a key for Groq, OpenRouter or Google
Gemini, which all have free plans. Each project then needs its own permission before parts of its
documents are sent. Keys are encrypted by Windows and never leave this computer, except to the
service they belong to.

On a hard disk, loading the chat model takes up to a minute after a break.

## Layout

| Folder | Contents |
|---|---|
| `backend/` | Python (FastAPI), port 8765, reachable only from this computer |
| `frontend/` | React, TypeScript, Tailwind CSS, Vite |
| `desktop/` | The Windows app: its window (Tauri) and the installer |
| `docs/` | Build plan, KPI results, user test |
| `data/` | Your projects database and search index, created on first use and never committed |

## Checks

```powershell
cd backend;  .\.venv\Scripts\python -m pytest
cd frontend; npm run build
```

The tests use a stand-in for the AI. To measure the real models on labelled sample
documents (Ollama must be running; `docs/KPI.md` has the results):

```powershell
cd backend;  .\.venv\Scripts\python -m evals.run
```
