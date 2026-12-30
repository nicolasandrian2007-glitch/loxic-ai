"""The search index: passages of the user's documents, stored on this computer.

SQLite remembers which files were read; Chroma holds the passages and their vectors.
"""

import json
import math
import re
import threading
import uuid
from collections import Counter
from collections.abc import Collection
from functools import lru_cache

import chromadb
from chromadb.config import Settings

from . import ai, jobs, sandbox
from .chunks import make_passages
from .config import data_dir
from .db import connect
from .errors import AppError
from .jobs import Job
from .readers import is_readable, read_whole_document

BATCH = 16
RESULTS = 8
# Below this, say "not found" instead of showing something unrelated. Measured with
# evals/run.py: real questions scored 0.49 or more, unrelated ones 0.39 or less.
MIN_SCORE = 0.40


# Held while the index changes, so revoking access cannot interleave with a file being added.
_write_lock = threading.Lock()


@lru_cache(maxsize=1)
def _open_store(path: str):
    return chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))


def _passages(project_id: int):
    # No embedding function: Chroma's default would download a model of its own.
    return _open_store(str(data_dir() / "index")).get_or_create_collection(
        f"project-{project_id}", embedding_function=None, metadata={"hnsw:space": "cosine"}
    )


def _folders(project_id: int) -> dict[int, str]:
    with connect() as db:
        rows = db.execute("SELECT id, path FROM folders WHERE project_id = ?", (project_id,))
        return {row["id"]: row["path"] for row in rows}


# Reading documents into the index


def start(project_id: int) -> None:
    ai.require_ready()
    jobs.start("index", project_id, lambda job: update(project_id, job), "Membaca dokumen", verb="Membaca ")


def update(project_id: int, job: Job) -> None:
    """Read new and changed files, and forget files that are gone."""
    todo = []
    for folder_id, root in _folders(project_id).items():
        with connect() as db:
            rows = db.execute("SELECT * FROM indexed_files WHERE folder_id = ?", (folder_id,))
            known = {row["path"]: (row["size"], row["modified_ns"]) for row in rows}
        found = {path for path in sandbox.walk_files(root) if is_readable(path)}
        for path in known.keys() - found:
            _forget_file(project_id, folder_id, path)
        for path in sorted(found):
            try:
                state = sandbox.file_state(root, path)
            except (AppError, OSError):
                continue  # Vanished since the listing.
            if known.get(path) != state:
                todo.append((folder_id, root, path, state))

    job.total = len(todo)
    for folder_id, root, path, state in todo:
        if job.stop.is_set():
            return
        job.current = path
        _add_file(project_id, folder_id, root, path, state, job)
        job.done += 1
    job.notes.append(f"{len(todo)} dokumen baru atau berubah dibaca" if todo else "Tidak ada dokumen baru")
    job.tab = "dokumen"


def _add_file(project_id: int, folder_id: int, root: str, path: str, state: tuple[int, int], job: Job) -> None:
    note = None
    passages, vectors = [], []
    try:
        parts = read_whole_document(sandbox.resolve_inside(root, path))
        passages = make_passages(parts)
        if not passages:
            note = "Tidak ada teks yang bisa dibaca. Mungkin hasil pindaian (scan) atau file kosong."
        elif any(part["next"] is not None for part in parts):
            note = "Tabel panjang: hanya 300 baris pertama tiap lembar yang bisa dicari."
    except AppError as error:
        note = error.message
        if error.status == 403:  # Open in another program: try again next time.
            state = (state[0], -1)

    # An error from the AI itself is not the file's fault: it ends the job, and the file is retried.
    for first in range(0, len(passages), BATCH):
        if job.stop.is_set():
            return
        batch = passages[first : first + BATCH]
        vectors += ai.embed_documents([_with_context(path, passage) for passage in batch])

    with _write_lock:
        if folder_id not in _folders(project_id):
            return  # Access was withdrawn while this file was being read.
        _drop_passages(project_id, folder_id, path)
        for first in range(0, len(passages), 1000):
            batch = range(first, min(first + 1000, len(passages)))
            _passages(project_id).add(
                ids=[uuid.uuid4().hex for _ in batch],
                embeddings=[vectors[number] for number in batch],
                documents=[passages[number]["text"] for number in batch],
                metadatas=[
                    {"folder_id": folder_id, "path": path, "place": json.dumps(passages[number]["place"])}
                    for number in batch
                ],
            )
        with connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO indexed_files VALUES (?, ?, ?, ?, ?)", (folder_id, path, *state, note)
            )


def _with_context(path: str, passage: dict) -> str:
    """What the model sees: a passage is easier to find when its file and heading are known."""
    place = passage["place"]
    heading = place.get("section") or place.get("sheet_name")
    return "\n".join(filter(None, [path.rsplit("/", 1)[-1], heading, passage["text"]]))


# Removing from the index


def _drop_passages(project_id: int, folder_id: int, path: str) -> None:
    _passages(project_id).delete(where={"$and": [{"folder_id": folder_id}, {"path": path}]})


def _forget_file(project_id: int, folder_id: int, path: str) -> None:
    with _write_lock:
        _drop_passages(project_id, folder_id, path)
        with connect() as db:
            for table in ("indexed_files", "document_details"):
                db.execute(f"DELETE FROM {table} WHERE folder_id = ? AND path = ?", (folder_id, path))


def rename_file(project_id: int, folder_id: int, old: str, new: str) -> None:
    """Follow a file the app itself moved, so it does not have to be read again."""
    with _write_lock:
        passages = _passages(project_id)
        found = passages.get(where={"$and": [{"folder_id": folder_id}, {"path": old}]}, include=["metadatas"])
        if found["ids"]:
            passages.update(ids=found["ids"], metadatas=[{**data, "path": new} for data in found["metadatas"]])
        with connect() as db:
            db.execute(
                "UPDATE OR REPLACE indexed_files SET path = ? WHERE folder_id = ? AND path = ?", (new, folder_id, old)
            )
            for table in ("chat_sources", "structure_checks", "document_details", "draft_sources"):
                db.execute(f"UPDATE OR REPLACE {table} SET path = ? WHERE folder_id = ? AND path = ?", (new, folder_id, old))


def forget_folder(project_id: int, folder_id: int) -> None:
    with _write_lock:
        with connect() as db:
            db.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
        _passages(project_id).delete(where={"folder_id": folder_id})


def forget_project(project_id: int) -> None:
    jobs.stop("index", project_id)
    with _write_lock:
        with connect() as db:
            db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        _passages(project_id)  # Creates it if missing, so that deleting cannot fail.
        _open_store(str(data_dir() / "index")).delete_collection(f"project-{project_id}")


# Searching

Skip = Collection[tuple[int, str]]


def _where(folders: dict[int, str], skip: Skip) -> dict:
    parts = []
    for folder_id in folders:
        paths = [path for folder, path in skip if folder == folder_id]
        inside = {"folder_id": folder_id}
        parts.append({"$and": [inside, {"path": {"$nin": paths}}]} if paths else inside)
    return parts[0] if len(parts) == 1 else {"$or": parts}


def search(
    project_id: int, question: str, min_score: float = MIN_SCORE, file: tuple[int, str] | None = None,
    skip: Skip = frozenset(),
) -> list[dict]:
    """The closest passages, best first. Only files that are still allowed and present.
    `file` (folder id and path) limits the search to one file; `skip` leaves files out."""
    folders = _folders(project_id)
    ai.require_ready()
    passages = _passages(project_id)
    if not folders or (file and file[0] not in folders) or passages.count() == 0:
        return []
    answer = passages.query(
        query_embeddings=[ai.embed_question(question)],
        n_results=RESULTS,
        where={"$and": [{"folder_id": file[0]}, {"path": file[1]}]} if file else _where(folders, skip),
    )
    with connect() as db:
        rows = db.execute(
            "SELECT i.* FROM indexed_files i JOIN folders f ON f.id = i.folder_id WHERE f.project_id = ?",
            (project_id,),
        )
        read_as = {(row["folder_id"], row["path"]): (row["size"], row["modified_ns"]) for row in rows}

    results = []
    for text, data, distance in zip(answer["documents"][0], answer["metadatas"][0], answer["distances"][0]):
        if 1 - distance < min_score:
            break  # Sorted by distance, so the rest is even further away.
        key = data["folder_id"], data["path"]
        try:
            state = sandbox.file_state(folders[key[0]], key[1])
        except (AppError, OSError):
            continue  # Moved or deleted: do not quote something the user cannot check.
        results.append(
            {
                "folder_id": key[0],
                "path": key[1],
                "text": text,
                "score": 1 - distance,
                "changed": state != read_as.get(key),
                **json.loads(data["place"]),
            }
        )
    return results


def passages_of(project_id: int, folder_id: int, path: str) -> list[dict]:
    """Everything the index holds of one file, in reading order."""
    root = _folders(project_id).get(folder_id)
    if root is None or not sandbox.exists(root, path):
        return []
    found = _passages(project_id).get(where={"$and": [{"folder_id": folder_id}, {"path": path}]})
    passages = [
        {"folder_id": folder_id, "path": path, "text": text, **json.loads(data["place"])}
        for text, data in zip(found["documents"], found["metadatas"])
    ]
    return sorted(passages, key=lambda passage: (passage.get("sheet", 0), passage["start"]))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def keyword_search(project_id: int, question: str, skip: Skip = frozenset()) -> list[dict]:
    """Passages that share the rarest words with the question (BM25), best first. Finds
    exact terms and names, which the search by meaning can miss in long documents."""
    folders = _folders(project_id)
    if not folders:
        return []
    found = _passages(project_id).get(where=_where(folders, skip))
    counts = [Counter(_words(text)) for text in found["documents"]]
    asked = set(_words(question))
    spread = {word: sum(word in count for count in counts) for word in asked}
    # Words that are nearly everywhere ("yang", "di") say nothing about the subject.
    asked = {word for word in asked if 0 < spread[word] <= max(1, len(counts) / 4)}
    if not asked:
        return []
    average = sum(count.total() for count in counts) / len(counts)
    scored = []
    for number, count in enumerate(counts):
        shared = [word for word in asked if word in count]
        if len(shared) < min(2, len(asked)):
            continue
        length = 0.25 + 0.75 * count.total() / average
        score = sum(
            math.log(1 + (len(counts) - spread[word] + 0.5) / (spread[word] + 0.5))
            * count[word] * 2.2 / (count[word] + 1.2 * length)
            for word in shared
        )
        scored.append((score, number))
    results = []
    for _, number in sorted(scored, reverse=True)[:RESULTS]:
        data = found["metadatas"][number]
        try:
            sandbox.file_state(folders[data["folder_id"]], data["path"])
        except (AppError, OSError):
            continue  # Moved or deleted.
        results.append(
            {"folder_id": data["folder_id"], "path": data["path"], "text": found["documents"][number],
             **json.loads(data["place"])}
        )
    return results
