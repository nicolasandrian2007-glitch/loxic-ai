import json
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from . import ai, jobs, sandbox, template_agent, word_export
from .db import connect
from .errors import AppError
from .projects import DocType, find_folder, load_project
from .readers.common import clean

router = APIRouter(prefix="/api/projects/{project_id}/template", dependencies=[Depends(ai.in_project)])
MAX_FILES = 1000
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _one_line(text: str) -> str:
    # Control characters would make the Word file unreadable.
    return " ".join(clean(text).split())


Line = Annotated[str, StringConstraints(max_length=300), AfterValidator(_one_line)]
Title = Annotated[str, StringConstraints(max_length=300), AfterValidator(_one_line), StringConstraints(min_length=1)]
Text = Annotated[str, StringConstraints(max_length=2000), AfterValidator(_one_line)]
Margin = Annotated[float, Field(ge=1, le=6)]


class Section(BaseModel):
    title: Title
    level: Literal[1, 2, 3]
    required: bool = True
    numbered: bool = True
    # Subsections of its own are expected here, so the check does not report them.
    open: bool = False
    purpose: Text = ""
    contents: Annotated[list[Line], Field(max_length=20)] = []
    example: Text = ""
    aliases: Annotated[list[Line], Field(max_length=40)] = []


class Format(BaseModel):
    font: Literal["Times New Roman", "Arial", "Calibri", "Cambria"]
    size: Literal[10, 11, 12, 13, 14]
    spacing: Literal[1, 1.15, 1.5, 2]
    top: Margin
    left: Margin
    right: Margin
    bottom: Margin


class Template(BaseModel):
    name: Title
    basis: Text = ""
    title: Line = ""
    numbering: Literal["bab", "angka", "tanpa"]
    cover: bool
    format: Format
    sections: Annotated[list[Section], Field(min_length=1, max_length=template_agent.MAX_SECTIONS)]


class LibraryItem(BaseModel):
    key: DocType
    name: str
    summary: str


class Place(BaseModel):
    title: str
    start: int
    page: int | None


class CheckedSection(BaseModel):
    title: str
    level: int
    required: bool
    by_ai: bool
    empty: bool
    misplaced: bool
    found: Place | None


class ExtraHeading(Place):
    level: int


class Check(BaseModel):
    folder_id: int
    path: str
    # The draft or the template changed after this check.
    outdated: bool
    items: list[CheckedSection]
    extra: list[ExtraHeading]
    headings: int
    note: str | None


class TemplateStatus(BaseModel):
    ai: ai.Status
    model: str
    running: bool
    step: str
    error: str | None
    library: list[LibraryItem]
    template: Template | None
    # Read from a document, waiting for the user to look at it.
    imported: Template | None
    check: Check | None


class Choice(BaseModel):
    key: DocType


class FileChoice(BaseModel):
    folder_id: int
    path: str


class Import(FileChoice):
    kind: Literal["example", "guideline"]


class DraftFile(BaseModel):
    folder_id: int
    path: str


@router.get("")
def show(project_id: int) -> TemplateStatus:
    # Asked first: a result is stored before its job ends, so a finished job means it is below.
    job = jobs.get("template", project_id)
    running, step, error = job.running, job.current, job.error
    with connect() as db:
        load_project(db, project_id)
        template, imported = _load(db, project_id, "current"), _load(db, project_id, "imported")
        checked = _load_check(db, project_id, template)
    return TemplateStatus(
        ai=ai.chat_status(),
        model=ai.CHAT_MODEL,
        running=running,
        step=step,
        error=error,
        library=[LibraryItem(key=key, **item) for key, item in template_agent.library().items()],
        template=template,
        imported=imported,
        check=checked,
    )


@router.post("")
def choose(project_id: int, choice: Choice) -> Template:
    """Start from a library template. It is copied, so changing it affects only this project."""
    with connect() as db:
        load_project(db, project_id)
        current = _load(db, project_id, "current")
        template = Template(**template_agent.library()[choice.key])
        template.title = current.title if current else ""
        _save(db, project_id, "current", template)
    return template


@router.put("")
def change(project_id: int, template: Template) -> Template:
    with connect() as db:
        load_project(db, project_id)
        if _load(db, project_id, "current") is None:
            raise AppError(404, "Pilih template dahulu.")
        data = template.model_dump()
        template_agent.tidy_levels(data["sections"])
        template = Template(**data)
        _save(db, project_id, "current", template)
    return template


@router.get("/files")
def files(project_id: int) -> list[DraftFile]:
    """Documents in the project's folders whose structure can be read."""
    with connect() as db:
        folders = load_project(db, project_id).folders
    found: list[DraftFile] = []
    for folder in folders:
        try:
            for path in sandbox.walk_files(folder.path):
                # "~$" marks the lock file Word keeps next to an open document.
                if path.lower().endswith(template_agent.READABLE) and not path.rsplit("/", 1)[-1].startswith("~$"):
                    found.append(DraftFile(folder_id=folder.id, path=path))
                    if len(found) >= MAX_FILES:
                        return found
        except AppError:
            continue  # A missing folder should not hide the others.
    return sorted(found, key=lambda file: (file.folder_id, file.path.casefold()))


@router.post("/import", status_code=202)
def import_template(project_id: int, request: Import) -> None:
    """Read a structure from a document. Nothing changes until the user accepts it."""
    with connect() as db:
        root = find_folder(db, project_id, request.folder_id)
    sandbox.resolve_inside(root, request.path)
    if request.kind == "guideline":
        ai.require_chat()
    read = template_agent.from_guideline if request.kind == "guideline" else template_agent.from_example

    def work(job: jobs.Job) -> None:
        template = Template(**read(root, request.path, job))
        with connect() as db:
            if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
                _save(db, project_id, "imported", template)
        job.notes.append(f"{len(template.sections)} bagian terbaca, menunggu persetujuan Anda")
        job.tab = "template"

    jobs.start("template", project_id, work, f"Membaca susunan dari {request.path}")


@router.post("/import/accept")
def accept_import(project_id: int) -> Template:
    with connect() as db:
        template = _load(db, project_id, "imported")
        if template is None:
            raise AppError(404, "Tidak ada template yang menunggu persetujuan.")
        current = _load(db, project_id, "current")
        template.title = current.title if current else ""
        _save(db, project_id, "current", template)
        db.execute("DELETE FROM templates WHERE project_id = ? AND slot = 'imported'", (project_id,))
    return template


@router.delete("/import", status_code=204)
def discard_import(project_id: int) -> None:
    with connect() as db:
        db.execute("DELETE FROM templates WHERE project_id = ? AND slot = 'imported'", (project_id,))


@router.delete("/job", status_code=202)
def stop(project_id: int) -> None:
    jobs.stop("template", project_id)


@router.post("/check", status_code=202)
def check(project_id: int, request: FileChoice) -> None:
    """Compare a draft with the template. The draft is only read."""
    with connect() as db:
        root = find_folder(db, project_id, request.folder_id)
        template = _require(db, project_id)
    sandbox.resolve_inside(root, request.path)
    def work(job: jobs.Job) -> None:
        template_agent.check(project_id, request.folder_id, root, request.path, template.model_dump(), job)
        job.tab = "template"

    jobs.start("template", project_id, work, f"Memeriksa susunan {request.path}")


@router.post("/sections/{position}/suggestions")
def suggest(project_id: int, position: int) -> list[str]:
    with connect() as db:
        template = _require(db, project_id)
    if not 0 <= position < len(template.sections):
        raise AppError(404, "Bagian tidak ditemukan.")
    with jobs.exclusive():  # The graphics card does one thing at a time.
        return template_agent.suggest(template.model_dump(), position)


@router.get("/docx")
def export(project_id: int, guide: bool = True) -> Response:
    """The template as a Word file. The browser saves it; no project folder is written to."""
    with connect() as db:
        template = _require(db, project_id)
    return Response(
        word_export.build(template.model_dump(), guide),
        media_type=DOCX,
        headers={"Content-Disposition": 'attachment; filename="template.docx"'},
    )


def _load(db: sqlite3.Connection, project_id: int, slot: str) -> Template | None:
    row = db.execute("SELECT data FROM templates WHERE project_id = ? AND slot = ?", (project_id, slot)).fetchone()
    return Template(**json.loads(row["data"])) if row else None


def _require(db: sqlite3.Connection, project_id: int) -> Template:
    load_project(db, project_id)
    template = _load(db, project_id, "current")
    if template is None:
        raise AppError(404, "Pilih template dahulu.")
    return template


def _save(db: sqlite3.Connection, project_id: int, slot: str, template: Template) -> None:
    db.execute(
        "INSERT OR REPLACE INTO templates (project_id, slot, data) VALUES (?, ?, ?)",
        (project_id, slot, template.model_dump_json()),
    )


def _load_check(db: sqlite3.Connection, project_id: int, template: Template | None) -> Check | None:
    row = db.execute(
        "SELECT c.*, f.path AS root FROM structure_checks c JOIN folders f ON f.id = c.folder_id WHERE c.project_id = ?",
        (project_id,),
    ).fetchone()
    if row is None or template is None:
        return None
    result = json.loads(row["result"])
    then = [(item["title"], item["level"], item["required"]) for item in result["items"]]
    now = [(section.title, section.level, section.required) for section in template.sections]
    try:
        same_file = sandbox.file_state(row["root"], row["path"]) == (row["size"], row["modified_ns"])
    except (AppError, OSError):
        same_file = False
    return Check(folder_id=row["folder_id"], path=row["path"], outdated=then != now or not same_file, **result)
