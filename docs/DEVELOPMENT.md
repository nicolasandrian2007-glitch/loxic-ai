# Developing LOXIC.AI

This page is for people who want to run or change the code. To simply use the app, see the
[README](../README.md).

## Run it from the code

Needs Windows, [Python 3.13](https://www.python.org/downloads/) and [Node.js](https://nodejs.org/).

Double-click `start.bat`, or run `.\start.bat` in a terminal. The first run installs the packages, then
the app opens at http://127.0.0.1:5173. Press Ctrl+C to stop. It keeps its own projects, apart from
those of the installed app.

Search, tidying, questions and drafts need [Ollama](https://ollama.com/download) and two models, about 4 GB
together. The page "Model AI" downloads them, or in a terminal:

```powershell
ollama pull qwen3-embedding:0.6b   # search
ollama pull qwen3.5:4b             # tidying files, questions, guidelines, drafts
```

To keep models on another drive, set the user environment variable `OLLAMA_MODELS` to a folder there
before installing Ollama. On a hard disk, loading the chat model takes up to a minute after a break.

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
documents (Ollama must be running; [KPI.md](KPI.md) has the results):

```powershell
cd backend;  .\.venv\Scripts\python -m evals.run
```

## More to read

- [PLAN.md](PLAN.md): how it was built, the design decisions and the known limits
- [KPI.md](KPI.md): what was measured, and what was not
- [UJI-PENGGUNA.md](UJI-PENGGUNA.md): tasks and questionnaire for testing with students (in Indonesian)
- [The Windows app](../desktop/README.md): how the installer is built
