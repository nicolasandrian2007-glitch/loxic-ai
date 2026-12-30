"""LOXIC.AI local backend. It only ever listens on this computer."""

import platform

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

VERSION = "0.1.0"

app = FastAPI(title="LOXIC.AI", version=VERSION)

# Reject requests addressed to any other hostname, so a website cannot reach
# this API by pointing its own domain at 127.0.0.1 (DNS rebinding).
# There is deliberately no CORS middleware: other origins get no access.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


class Health(BaseModel):
    status: str
    version: str
    python: str


@app.get("/api/health")
def health() -> Health:
    return Health(status="ok", version=VERSION, python=platform.python_version())
