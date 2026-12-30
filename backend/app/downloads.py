"""Downloads the local AI models through Ollama, so nobody has to type commands."""

import json
import threading
from dataclasses import dataclass, field

import httpx

from . import ai
from .errors import AppError

# In this order: the small one already makes search work.
MODELS = (ai.SEARCH_MODEL, ai.CHAT_MODEL)
FAILED = "Unduhan terputus. Periksa internet dan ruang kosong di disk, lalu coba lagi. Yang sudah terunduh tidak hilang."


@dataclass
class Download:
    running: bool = False
    model: str = ""
    done: int = 0
    total: int = 0
    error: str | None = None
    stop: threading.Event = field(default_factory=threading.Event)


_now = Download()
_lock = threading.Lock()


def show() -> Download:
    return _now


def missing() -> list[str] | None:
    """The models that still have to be downloaded. None if Ollama does not run."""
    models = ai.installed()
    return None if models is None else [model for model in MODELS if model not in models]


def start() -> None:
    global _now
    if missing() is None:
        raise AppError(503, ai.NOT_RUNNING)
    with _lock:
        if _now.running:
            return
        _now = Download(running=True)
    threading.Thread(target=_run, args=(_now,), daemon=True).start()


def stop() -> None:
    _now.stop.set()


def _run(download: Download) -> None:
    try:
        for model in missing() or []:
            if download.stop.is_set():
                break
            download.model, download.done, download.total = model, 0, 0
            _pull(model, download)
    except AppError as error:
        download.error = error.message
    except (httpx.HTTPError, ValueError):
        download.error = FAILED
    finally:
        download.running = False


def _pull(model: str, download: Download) -> None:
    # A model comes in several files, each reported on its own.
    files: dict[str, tuple[int, int]] = {}
    with ai._client(120) as client, client.stream("POST", "/api/pull", json={"model": model}) as answer:
        answer.raise_for_status()
        for line in answer.iter_lines():
            if download.stop.is_set():
                return  # Closing the connection makes Ollama stop too. It continues there next time.
            news = json.loads(line) if line else {}
            if "error" in news:
                raise AppError(502, FAILED)
            if "digest" in news and "total" in news:
                files[news["digest"]] = news.get("completed", 0), news["total"]
                download.done, download.total = (sum(part) for part in zip(*files.values(), strict=True))
