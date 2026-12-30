import json
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, StringConstraints

from . import ai, jobs, manager
from .db import connect
from .errors import AppError
from .projects import load_project

router = APIRouter(prefix="/api/projects/{project_id}/chat", dependencies=[Depends(ai.in_project)])


# Without the question itself, so that clearing the conversation really removes it.
TITLE = "Menjawab pertanyaan"


class Question(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)]


class Statement(BaseModel):
    text: str
    source: int
    quote: str
    # What the check could not confirm in the source, if anything.
    problem: Literal["quote", "number", "support"] | None


class Source(BaseModel):
    number: int
    folder_id: int
    path: str
    available: bool
    start: int
    page: int | None = None
    page_label: str | None = None
    section: str | None = None
    sheet: int | None = 0
    sheet_name: str | None = None
    first_row: int | None = None


class Message(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    kind: Literal["text", "answer", "not_found", "error"]
    text: str
    statements: list[Statement]
    sources: list[Source]


class Chat(BaseModel):
    ai: ai.Status
    model: str
    running: bool
    step: str
    error: str | None
    files: int
    messages: list[Message]


@router.get("")
def show(project_id: int) -> Chat:
    # Asked first: an answer is stored before its job ends, so a finished job means it is below.
    job = jobs.get("chat", project_id)
    running, step, error = job.running, job.current, job.error
    with connect() as db:
        allowed = {folder.id for folder in load_project(db, project_id).folders}
        files = db.execute(
            "SELECT count(*) FROM indexed_files i JOIN folders f ON f.id = i.folder_id WHERE f.project_id = ?",
            (project_id,),
        ).fetchone()[0]
        sources: dict[int, list[Source]] = {}
        for row in db.execute(
            "SELECT s.* FROM chat_sources s JOIN chat_messages m ON m.id = s.message_id "
            "WHERE m.project_id = ? ORDER BY s.message_id, s.number",
            (project_id,),
        ):
            sources.setdefault(row["message_id"], []).append(
                Source(
                    number=row["number"],
                    folder_id=row["folder_id"],
                    path=row["path"],
                    available=row["folder_id"] in allowed,
                    **json.loads(row["place"]),
                )
            )
        rows = db.execute("SELECT * FROM chat_messages WHERE project_id = ? ORDER BY id", (project_id,)).fetchall()
    return Chat(
        ai=ai.chat_status(),
        model=ai.CHAT_MODEL,
        running=running,
        step=step,
        error=error,
        files=files,
        messages=[
            Message(
                id=row["id"],
                role=row["role"],
                kind=row["kind"],
                text=row["text"],
                statements=json.loads(row["statements"]),
                sources=sources.get(row["id"], []),
            )
            for row in rows
        ],
    )


@router.post("", status_code=202)
def ask(project_id: int, question: Question) -> None:
    """Hand a message to the Manager Agent, which answers in the background."""
    with connect() as db:
        load_project(db, project_id)
    ai.require_chat()
    with connect() as db:
        message_id = manager.add_question(db, project_id, question.text)
        # Inside the transaction: if another job is running, the question is not kept either.
        jobs.start("chat", project_id, lambda job: manager.reply(project_id, message_id, question.text, job), TITLE)


@router.post("/prepare", status_code=202)
def prepare(project_id: int, background: BackgroundTasks) -> None:
    """Called when the chat is opened: load the model while the user is still typing."""
    with connect() as db:
        load_project(db, project_id)
    background.add_task(_load_quietly)


def _load_quietly() -> None:
    try:
        if ai.chat_status() == "ready" and not ai.chat_is_loaded():
            ai.load_chat()
    except AppError:
        pass  # Asking a question will report the problem.


@router.delete("/current", status_code=202)
def stop(project_id: int) -> None:
    """Stop after the current step."""
    jobs.stop("chat", project_id)


@router.delete("", status_code=204)
def clear(project_id: int) -> None:
    """Forget the conversation."""
    if jobs.get("chat", project_id).running:
        raise AppError(409, "Tunggu sampai jawaban selesai, atau hentikan dahulu.")
    with connect() as db:
        load_project(db, project_id)
        db.execute("DELETE FROM chat_messages WHERE project_id = ?", (project_id,))
