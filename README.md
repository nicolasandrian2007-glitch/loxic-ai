# LOXIC.AI

A local-first desktop workspace that helps students research and write academic
documents, using several cooperating AI agents. Early development: see
[docs/PLAN.md](docs/PLAN.md) for what works and what comes next.

## Run it

Needs Windows, [Python 3.13](https://www.python.org/downloads/) and [Node.js](https://nodejs.org/).

Double-click `start.bat`, or run `.\start.bat` in a terminal. The first run installs
the packages, then the app opens at http://127.0.0.1:5173. Press Ctrl+C to stop.

## Layout

| Folder | Contents |
|---|---|
| `backend/` | Python (FastAPI), port 8765, reachable only from this computer |
| `frontend/` | React, TypeScript, Tailwind CSS, Vite |
| `docs/` | Build plan |
| `data/` | Your projects database, created on first use and never committed |

## Checks

```powershell
cd backend;  .\.venv\Scripts\python -m pytest
cd frontend; npm run build
```
