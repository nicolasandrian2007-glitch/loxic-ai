from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StringConstraints

from . import ai, index, jobs
from .db import connect
from .projects import load_project

router = APIRouter(prefix="/api/projects/{project_id}", dependencies=[Depends(ai.in_project)])


class FileNote(BaseModel):
    path: str
    note: str


class IndexStatus(BaseModel):
    ai: ai.Status
    running: bool
    total: int
    done: int
    current: str
    error: str | None
    files: int
    notes: list[FileNote]


class SearchResult(BaseModel):
    folder_id: int
    path: str
    text: str
    score: float
    changed: bool
    start: int
    page: int | None = None
    page_label: str | None = None
    section: str | None = None
    sheet: int = 0
    sheet_name: str | None = None
    first_row: int | None = None


def _require_project(project_id: int) -> None:
    with connect() as db:
        load_project(db, project_id)


@router.get("/index")
def index_status(project_id: int) -> IndexStatus:
    with connect() as db:
        load_project(db, project_id)
        files = db.execute(
            "SELECT i.path, i.note FROM indexed_files i JOIN folders f ON f.id = i.folder_id "
            "WHERE f.project_id = ? ORDER BY i.path",
            (project_id,),
        ).fetchall()
    job = jobs.get("index", project_id)
    return IndexStatus(
        ai=ai.status(),
        running=job.running,
        total=job.total,
        done=job.done,
        current=job.current,
        error=job.error,
        files=len(files),
        notes=[FileNote(**dict(file)) for file in files if file["note"]],
    )


@router.post("/index", status_code=202)
def start_indexing(project_id: int) -> None:
    """Read new and changed documents in the background."""
    _require_project(project_id)
    index.start(project_id)


@router.delete("/index", status_code=202)
def stop_indexing(project_id: int) -> None:
    """Stop after the current step. What was already read is kept."""
    _require_project(project_id)
    jobs.stop("index", project_id)


@router.get("/search")
def search(
    project_id: int,
    q: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500), Query()],
) -> list[SearchResult]:
    _require_project(project_id)
    return [SearchResult(**result) for result in index.search(project_id, q)]
