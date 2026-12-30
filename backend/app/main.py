"""LOXIC.AI local backend. It only ever listens on this computer."""

import platform

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .ai_settings import router as ai_router
from .chat import router as chat_router
from .config import APP_ORIGINS
from .errors import AppError
from .office import router as office_router
from .projects import router as projects_router
from .research import router as research_router
from .search import router as search_router
from .templates import router as template_router
from .tidy import router as tidy_router
from .writing import router as writing_router

VERSION = "0.11.0"

app = FastAPI(title="LOXIC.AI", version=VERSION)
app.include_router(projects_router)
app.include_router(search_router)
app.include_router(tidy_router)
app.include_router(chat_router)
app.include_router(template_router)
app.include_router(research_router)
app.include_router(writing_router)
app.include_router(office_router)
app.include_router(ai_router)


@app.middleware("http")
async def only_our_frontend(request: Request, call_next):
    # Without this, any website open in the browser could send commands here:
    # browsers deliver simple cross-site POSTs even when CORS hides the answer.
    origin = request.headers.get("origin")
    if origin is not None and origin not in APP_ORIGINS:
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    return await call_next(request)


# Reject requests addressed to any other hostname, so a website cannot reach
# this API by pointing its own domain at 127.0.0.1 (DNS rebinding).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(AppError)
def show_app_error(_: Request, error: AppError) -> JSONResponse:
    return JSONResponse({"detail": error.message}, status_code=error.status)


class Health(BaseModel):
    status: str
    version: str
    python: str


@app.get("/api/health")
def health() -> Health:
    return Health(status="ok", version=VERSION, python=platform.python_version())
