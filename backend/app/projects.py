import sqlite3
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, StringConstraints

from . import index, jobs, sandbox
from .db import connect
from .errors import AppError
from .folder_dialog import ask_for_folder
from .readers import is_readable, read_document

router = APIRouter(prefix="/api")

DocType = Literal[
    "laporan_praktikum", "laporan_proyek", "makalah", "proposal_penelitian", "skripsi", "artikel_ilmiah"
]


class NewProject(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    doc_type: DocType


class NewFolder(BaseModel):
    path: str


class Folder(BaseModel):
    id: int
    path: str


class Project(BaseModel):
    id: int
    name: str
    doc_type: DocType
    created_at: str
    folders: list[Folder]


class Entry(BaseModel):
    name: str
    kind: Literal["folder", "file"]
    size: int | None
    modified: float
    readable: bool


class Block(BaseModel):
    type: Literal["page", "heading", "text", "table"]
    text: str | None = None
    level: int | None = None
    section: str | None = None
    page: int | None = None
    page_label: str | None = None
    rows: list[list[str]] | None = None
    first_row: int | None = None


class Document(BaseModel):
    kind: Literal["pdf", "docx", "csv", "xlsx"]
    blocks: list[Block]
    start: int
    count: int
    total: int | None
    previous: int | None
    next: int | None
    sheets: list[str]
    notes: list[str]


class ChosenFolder(BaseModel):
    path: str | None


def load_project(db: sqlite3.Connection, project_id: int) -> Project:
    row = db.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise AppError(404, "Proyek tidak ditemukan.")
    folders = db.execute("SELECT id, path FROM folders WHERE project_id = ? ORDER BY id", (project_id,))
    return Project(**dict(row), folders=[Folder(**dict(folder)) for folder in folders])


@router.get("/projects")
def list_projects() -> list[Project]:
    with connect() as db:
        ids = [row["id"] for row in db.execute("SELECT id FROM projects ORDER BY id DESC")]
        return [load_project(db, project_id) for project_id in ids]


@router.post("/projects", status_code=201)
def create_project(new: NewProject) -> Project:
    with connect() as db:
        cursor = db.execute("INSERT INTO projects (name, doc_type) VALUES (?, ?)", (new.name, new.doc_type))
        return load_project(db, cursor.lastrowid)


@router.get("/projects/{project_id}")
def get_project(project_id: int) -> Project:
    with connect() as db:
        return load_project(db, project_id)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int) -> None:
    """Forget a project. The user's own files are not touched."""
    with connect() as db:
        load_project(db, project_id)
    jobs.stop("tidy", project_id)
    jobs.stop("chat", project_id)
    jobs.stop("template", project_id)
    jobs.stop("research", project_id)
    jobs.stop("writing", project_id)
    jobs.stop("office", project_id)
    index.forget_project(project_id)


@router.post("/projects/{project_id}/folders", status_code=201)
def allow_folder(project_id: int, new: NewFolder) -> Project:
    path = sandbox.check_new_folder(new.path)
    with connect() as db:
        for folder in load_project(db, project_id).folders:
            existing = Path(folder.path)
            if path.is_relative_to(existing):
                raise AppError(409, "Folder ini sudah termasuk dalam folder yang diizinkan.")
            if existing.is_relative_to(path):
                raise AppError(409, f"Folder ini mencakup {existing}. Hapus folder itu dari proyek dahulu.")
        db.execute("INSERT INTO folders (project_id, path) VALUES (?, ?)", (project_id, str(path)))
        return load_project(db, project_id)


@router.delete("/projects/{project_id}/folders/{folder_id}", status_code=204)
def disallow_folder(project_id: int, folder_id: int) -> None:
    """Withdraw access. The folder itself is not touched."""
    with connect() as db:
        find_folder(db, project_id, folder_id)
    index.forget_folder(project_id, folder_id)


@router.get("/projects/{project_id}/folders/{folder_id}/files")
def list_files(project_id: int, folder_id: int, path: str = "") -> list[Entry]:
    with connect() as db:
        root = find_folder(db, project_id, folder_id)
    return [
        Entry(**entry, readable=entry["kind"] == "file" and is_readable(entry["name"]))
        for entry in sandbox.list_folder(root, path)
    ]


@router.get("/projects/{project_id}/folders/{folder_id}/document")
def open_document(
    project_id: int,
    folder_id: int,
    path: str,
    start: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    sheet: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> Document:
    """Read one screenful of a file. `start` counts pages, paragraphs or rows."""
    with connect() as db:
        root = find_folder(db, project_id, folder_id)
    return Document(**read_document(sandbox.resolve_inside(root, path), start, sheet))


@router.post("/folder-dialog")
def choose_folder() -> ChosenFolder:
    """Let the user pick a folder. Picking alone grants no access."""
    return ChosenFolder(path=ask_for_folder())


def find_folder(db: sqlite3.Connection, project_id: int, folder_id: int) -> str:
    row = db.execute(
        "SELECT path FROM folders WHERE id = ? AND project_id = ?", (folder_id, project_id)
    ).fetchone()
    if row is None:
        raise AppError(404, "Folder tidak ada dalam proyek ini.")
    return row["path"]
