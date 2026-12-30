"""Local AI through Ollama. Other code only calls these functions, so another engine
or a cloud model (Part 11) can take Ollama's place without changes elsewhere."""

import json
from typing import Literal

import httpx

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

Status = Literal["ready", "no_ollama", "no_model"]


def _client(timeout: float) -> httpx.Client:
    # trust_env=False: a proxy setting must never carry document text elsewhere.
    return httpx.Client(base_url=OLLAMA, timeout=timeout, trust_env=False)


def status(model: str = SEARCH_MODEL) -> Status:
    try:
        with _client(3) as client:
            answer = client.get("/api/tags").raise_for_status().json()
    except (httpx.HTTPError, ValueError):
        return "no_ollama"
    return "ready" if any(found["name"] == model for found in answer["models"]) else "no_model"


def require_ready(model: str = SEARCH_MODEL) -> None:
    match status(model):
        case "no_ollama":
            raise AppError(503, "Ollama belum berjalan. Buka Ollama dari menu Start, lalu coba lagi.")
        case "no_model":
            raise AppError(503, f"Model AI belum ada. Jalankan di terminal: ollama pull {model}")


def chat_is_loaded() -> bool:
    """Loading the chat model from a hard disk can take a minute."""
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


def ask_json(instructions: str, question: str, answer_format: dict, max_tokens: int = 400) -> dict:
    """Ask the chat model for an answer that follows a JSON schema."""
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
