"""The AI that all agents use: Ollama on this computer, or a cloud model if the user turned
that on for the project. This is the only place that decides between the two."""

import json
import threading
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal

import httpx

from . import cloud
from .errors import AppError

# Fixed on purpose: document text goes to this address, so it must be this computer.
OLLAMA = "http://127.0.0.1:11434"
# Small (639 MB), and trained on 100+ languages including Indonesian.
SEARCH_MODEL = "qwen3-embedding:0.6b"
# Small enough for an 8 GB graphics card, and for 16 GB of memory without one.
CHAT_MODEL = "qwen3.5:4b"
KEEP_LOADED = "10m"
# Tokens the chat model can read and write at once. The same for every call, because a
# change makes Ollama load the model again.
CONTEXT = 12288

NOT_RUNNING = "Ollama belum berjalan. Buka Ollama dari menu Start, lalu coba lagi."
Status = Literal["ready", "no_ollama", "no_model"]


@dataclass
class _Work:
    """What is being done now, and for which project."""

    project_id: int
    stop: threading.Event = field(default_factory=threading.Event)
    # What the user should hear afterwards about where the AI ran.
    notes: list[str] = field(default_factory=list)
    # The cloud failed in a way that will not pass soon, so the rest is done here.
    given_up: bool = False


# Empty means: no project, so only this computer. Forgetting to set it can never send anything.
_work: ContextVar[_Work | None] = ContextVar("work", default=None)


async def in_project(project_id: int) -> None:
    """For the routes of a project. Async, because only then the route itself sees the value."""
    _work.set(_Work(project_id))


def begin(project_id: int, stop: threading.Event, notes: list[str]) -> None:
    """For a background job, at the start of its own thread."""
    _work.set(_Work(project_id, stop, notes))


def _cloud() -> cloud.Choice | None:
    """Asked again for every question, so turning the cloud off works at once."""
    work = _work.get()
    return None if work is None or work.given_up else cloud.choice_of(work.project_id)


def chat_status() -> Status:
    return "ready" if _cloud() else status(CHAT_MODEL)


def require_chat() -> None:
    if not _cloud():
        require_ready(CHAT_MODEL)


def _client(timeout: float) -> httpx.Client:
    # trust_env=False: a proxy setting must never carry document text elsewhere.
    return httpx.Client(base_url=OLLAMA, timeout=timeout, trust_env=False)


def installed() -> set[str] | None:
    """The models Ollama has. None if Ollama does not run."""
    try:
        with _client(3) as client:
            # Windows takes two seconds to say that nothing is there, on this computer far too long.
            answer = client.get("/api/tags", timeout=httpx.Timeout(3, connect=0.5)).raise_for_status().json()
            return {found["name"] for found in answer["models"]}
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def status(model: str = SEARCH_MODEL) -> Status:
    models = installed()
    if models is None:
        return "no_ollama"
    return "ready" if model in models else "no_model"


def require_ready(model: str = SEARCH_MODEL) -> None:
    match status(model):
        case "no_ollama":
            raise AppError(503, NOT_RUNNING)
        case "no_model":
            raise AppError(503, f"Model AI {model} belum ada. Unduh lewat halaman Model AI.")


def chat_is_loaded() -> bool:
    """Loading the chat model from a hard disk can take a minute."""
    if _cloud():
        return True  # Nothing to wait for.
    try:
        with _client(3) as client:
            loaded = client.get("/api/ps").raise_for_status().json()["models"]
    except (httpx.HTTPError, ValueError, KeyError):
        return False
    return any(model["name"] == CHAT_MODEL for model in loaded)


def load_chat() -> None:
    """Load the chat model, so the first question does not have to wait for it."""
    _post("/api/chat", {"model": CHAT_MODEL, "messages": [], "keep_alive": KEEP_LOADED, "options": {"num_ctx": CONTEXT}})


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts)


def embed_question(question: str) -> list[float]:
    # The model expects an instruction in front of questions, but not of documents.
    task = "Given a student's search query, retrieve passages from academic documents that answer it"
    return _embed([f"Instruct: {task}\nQuery:{question}"])[0]


def ask_json(
    instructions: str, question: str, answer_format: dict, max_tokens: int = 400, small: bool = False
) -> dict:
    """Ask the chat model for an answer that follows a JSON schema.

    `small` marks simple questions that come in large numbers, one per file or sentence. They
    stay on this computer when it can answer them: free cloud plans allow few questions a day.
    """
    choice = _cloud()
    if choice is None or (small and status(CHAT_MODEL) == "ready"):
        return _ask_local(instructions, question, answer_format, max_tokens)
    work = _work.get()
    try:
        answer = cloud.ask_json(choice, instructions, question, answer_format, max_tokens, work.stop.wait)
    except cloud.Failed as problem:
        work.given_up = problem.lasting
        if status(CHAT_MODEL) != "ready":
            raise AppError(503, f"{choice.name} gagal: {problem.reason}. AI lokal juga belum siap di komputer ini.") from None
        _tell(work, f"{choice.name} gagal ({problem.reason}), jadi dilanjutkan dengan AI lokal")
        return _ask_local(instructions, question, answer_format, max_tokens)
    _tell(work, f"Dibantu {choice.name}, model {choice.model}")
    return answer


def _tell(work: _Work, note: str) -> None:
    if note not in work.notes:
        work.notes.append(note)


def _ask_local(instructions: str, question: str, answer_format: dict, max_tokens: int) -> dict:
    body = {
        "model": CHAT_MODEL,
        "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": question}],
        "format": answer_format,
        "stream": False,
        "think": False,
        "keep_alive": KEEP_LOADED,
        # Temperature 0: sorting the same file twice should give the same answer.
        "options": {"temperature": 0, "num_ctx": CONTEXT, "num_predict": max_tokens},
    }
    try:
        return json.loads(_post("/api/chat", body)["message"]["content"])
    except (ValueError, KeyError):
        raise AppError(502, "AI lokal memberi jawaban yang tidak lengkap. Coba lagi.") from None


def _embed(texts: list[str]) -> list[list[float]]:
    return _post("/api/embed", {"model": SEARCH_MODEL, "input": texts, "keep_alive": KEEP_LOADED})["embeddings"]


def _post(path: str, body: dict) -> dict:
    try:
        # The first call can be slow, because the model is loaded from a hard disk.
        with _client(300) as client:
            return client.post(path, json=body).raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        raise AppError(503, "AI lokal gagal merespons. Pastikan Ollama berjalan, lalu coba lagi.") from None
