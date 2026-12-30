import datetime
import json
import sqlite3
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, StringConstraints

from . import ai, jobs, research_agent
from .db import connect
from .errors import AppError
from .projects import load_project

router = APIRouter(prefix="/api/projects/{project_id}/research", dependencies=[Depends(ai.in_project)])

Mode = Literal["lokal", "dasar", "gabungan"]
Kind = Literal["jurnal", "prosiding", "buku", "skripsi", "pracetak", "lainnya"]
State = Literal["found", "approved", "rejected"]
KIND_NAMES = {
    "jurnal": "Artikel jurnal", "prosiding": "Prosiding", "buku": "Buku", "skripsi": "Skripsi atau tesis",
    "pracetak": "Pracetak", "lainnya": "Jenis lain",
}  # fmt: skip


class Rules(BaseModel):
    """What counts as a suitable source. Anything else needs the user's explicit approval."""

    year_from: Annotated[int, Field(ge=1900, le=2100)] | None = None
    kinds: Annotated[list[Kind], Field(min_length=1)] = ["jurnal", "prosiding", "buku"]
    require_doi: bool = False


class Settings(BaseModel):
    mode: Mode
    rules: Rules


class Source(BaseModel):
    id: int
    state: State
    doi: str | None
    title: str
    authors: list[str]
    year: int | None
    venue: str
    kind: Kind
    url: str | None
    pdf_url: str | None
    abstract: str
    found_in: list[str]
    check: Literal["verified", "other_details", "mismatch", "unregistered", "no_doi", "unchecked"]
    registered_title: str | None
    # Reasons why approving needs a confirmation, in the user's words.
    issues: list[str]
    # The reasons the user saw and accepted.
    accepted: list[str]


class CheckedReference(BaseModel):
    text: str
    status: Literal["match", "differs", "wrong_doi", "not_found", "unchecked"]
    differences: list[str]
    source_id: int | None


class Run(BaseModel):
    kind: Literal["search", "check"]
    topic: str = ""
    # Exactly what was sent to the catalogues.
    queries: list[str] = []
    problems: list[str] = []
    references: list[CheckedReference] = []
    # Papers in this result that were already approved or rejected.
    known: int = 0


class Research(BaseModel):
    ai: ai.Status
    model: str
    running: bool
    step: str
    error: str | None
    settings: Settings
    run: Run | None
    found: list[Source]
    approved: list[Source]
    rejected: list[Source]


class Topic(BaseModel):
    topic: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class References(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=20_000)]


class Decision(BaseModel):
    state: State
    # The issues the user was shown and accepted. Others that turned up since are not covered.
    accepted: list[str] = []


@router.get("")
def show(project_id: int) -> Research:
    # Asked first: a result is stored before its job ends, so a finished job means it is below.
    job = jobs.get("research", project_id)
    running, step, error = job.running, job.current, job.error
    with connect() as db:
        load_project(db, project_id)
        settings = _settings(db, project_id)
        row = db.execute("SELECT data FROM research_runs WHERE project_id = ?", (project_id,)).fetchone()
        rows = db.execute("SELECT * FROM sources WHERE project_id = ? ORDER BY position, id", (project_id,)).fetchall()
    sources = [_source(row, settings.rules) for row in rows]
    by_state = {state: [source for source in sources if source.state == state] for state in State.__args__}
    # Suitable sources first; the order of relevance stays the same within each half.
    by_state["found"].sort(key=lambda source: bool(source.issues))
    chat = ai.chat_status()
    return Research(
        ai=chat if chat != "ready" else ai.status(ai.SEARCH_MODEL),
        model=ai.CHAT_MODEL if chat == "no_model" else ai.SEARCH_MODEL,
        running=running,
        step=step,
        error=error,
        settings=settings,
        run=Run(**json.loads(row["data"])) if row else None,
        **by_state,
    )


@router.put("/settings")
def change_settings(project_id: int, settings: Settings) -> Settings:
    with connect() as db:
        load_project(db, project_id)
        db.execute(
            "INSERT OR REPLACE INTO research_settings (project_id, data) VALUES (?, ?)",
            (project_id, settings.model_dump_json()),
        )
    if settings.mode == "lokal":
        jobs.stop("research", project_id)
        jobs.stop("office", project_id)  # It may be about to search too.
    return settings


@router.post("/search", status_code=202)
def search(project_id: int, request: Topic) -> None:
    """Find papers about a topic. Only the search words leave this computer."""
    jobs.start("research", project_id, prepare_search(project_id, request), f"Mencari jurnal: {request.topic}")


def prepare_search(project_id: int, request: Topic) -> Callable[[jobs.Job], None]:
    _require_online(project_id)
    research_agent.require_ready()

    def work(job: jobs.Job) -> None:
        result = research_agent.find(request.topic, job)
        if job.stop.is_set():
            return
        run = Run(kind="search", topic=request.topic, queries=result["queries"], problems=result["problems"])
        _store(project_id, run, result["records"])
        job.notes.append(f"{len(result['records'])} karya ditemukan")
        job.tab = "sumber"

    return work


@router.post("/check", status_code=202)
def check(project_id: int, request: References) -> None:
    """Check whether references the user already has really exist. Works without the AI."""
    _require_online(project_id)
    references = research_agent.require_references(request.text)

    def work(job: jobs.Job) -> None:
        result = research_agent.check(references, job)
        if job.stop.is_set():
            return
        items = [CheckedReference(**item, source_id=None) for item in result["items"]]
        _store(project_id, Run(kind="check", references=items), result["records"])
        job.notes.append(f"{sum(item.status == 'match' for item in items)} dari {len(items)} referensi cocok")
        job.tab = "sumber"

    jobs.start("research", project_id, work, "Memeriksa referensi")


@router.delete("/job", status_code=202)
def stop(project_id: int) -> None:
    jobs.stop("research", project_id)


@router.post("/sources/{source_id}/decision")
def decide(project_id: int, source_id: int, decision: Decision) -> Source:
    with connect() as db:
        load_project(db, project_id)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM sources WHERE id = ? AND project_id = ?", (source_id, project_id)).fetchone()
        if row is None:
            raise AppError(404, "Sumber ini sudah tidak ada di daftar.")
        rules = _settings(db, project_id).rules
        source = _source(row, rules)
        accepted: list[str] = []
        if decision.state == "approved":
            if source.check == "mismatch":
                raise AppError(409, "DOI ini milik karya lain, jadi datanya tidak bisa dipercaya sebagai sumber.")
            if missing := [issue for issue in source.issues if issue not in decision.accepted]:
                raise AppError(409, f"Perlu persetujuan khusus: {'; '.join(missing)}.")
            accepted = source.issues
        db.execute(
            "UPDATE sources SET state = ?, accepted = ? WHERE id = ?",
            (decision.state, json.dumps(accepted, ensure_ascii=False), source_id),
        )
        row = db.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return _source(row, rules)


@router.get("/ris")
def export(project_id: int) -> Response:
    """The approved sources, for Mendeley or Zotero."""
    with connect() as db:
        load_project(db, project_id)
        rows = db.execute(
            "SELECT data FROM sources WHERE project_id = ? AND state = 'approved' ORDER BY id", (project_id,)
        ).fetchall()
    return Response(
        "".join(_ris(json.loads(row["data"])) for row in rows),
        media_type="application/x-research-info-systems",
        headers={"Content-Disposition": 'attachment; filename="sumber.ris"'},
    )


def _require_online(project_id: int) -> None:
    with connect() as db:
        load_project(db, project_id)
        if _settings(db, project_id).mode == "lokal":
            raise AppError(409, "Proyek ini hanya memakai dokumen lokal. Ubah mode sumbernya untuk mencari di internet.")


def _settings(db: sqlite3.Connection, project_id: int) -> Settings:
    row = db.execute("SELECT data FROM research_settings WHERE project_id = ?", (project_id,)).fetchone()
    if row:
        return Settings(**json.loads(row["data"]))
    # Nothing goes online until the user chooses so.
    return Settings(mode="lokal", rules=Rules(year_from=datetime.date.today().year - 10))


def issues(record: dict, rules: Rules) -> list[str]:
    found = []
    if record["retracted"]:
        found.append("sudah ditarik oleh penerbitnya (retracted)")
    if record["suspicious"]:
        found.append("jurnalnya diduga situs tiruan (hijacked journal)")
    match record["check"]:
        case "mismatch":
            found.append("DOI milik karya lain")
        case "unregistered":
            found.append("DOI tidak terdaftar")
        case "unchecked":
            found.append("DOI belum bisa diperiksa")
        case "other_details":
            found.append("judul atau tahun di catatan DOI berbeda")
    if rules.year_from and not record["year"]:
        found.append("tahun terbit tidak diketahui")
    elif rules.year_from and record["year"] < rules.year_from:
        found.append(f"terbit {record['year']}, sebelum {rules.year_from}")
    if record["kind"] not in rules.kinds:
        found.append(f"jenis: {KIND_NAMES[record['kind']].lower()}")
    if rules.require_doi and not record["doi"]:
        found.append("tidak punya DOI")
    return found


def _source(row: sqlite3.Row, rules: Rules) -> Source:
    data = json.loads(row["data"])
    return Source(
        **data, id=row["id"], state=row["state"], issues=issues(data, rules), accepted=json.loads(row["accepted"])
    )


def for_writing(db: sqlite3.Connection, project_id: int) -> tuple[Mode, dict[str, dict], list[dict]]:
    """The source mode, the papers a draft may use (by key), and approved ones it may not,
    because an objection came up that the user has not accepted."""
    settings = _settings(db, project_id)
    usable, held_back = {}, []
    if settings.mode != "lokal":
        rows = db.execute(
            "SELECT * FROM sources WHERE project_id = ? AND state = 'approved' ORDER BY id", (project_id,)
        )
        for row in rows:
            record = json.loads(row["data"])
            accepted = json.loads(row["accepted"])
            if [issue for issue in issues(record, settings.rules) if issue not in accepted]:
                held_back.append(record)
            else:
                usable[row["key"]] = record
    return settings.mode, usable, held_back


def _key(record: dict) -> str:
    return record["doi"] or f"{' '.join(research_agent.words(record['title']))}|{record['year']}"


def _store(project_id: int, run: Run, records: list[dict | None]) -> None:
    """Replace the previous result. Decisions the user made are kept."""
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            return  # Deleted while the search was running.
        db.execute("DELETE FROM sources WHERE project_id = ? AND state = 'found'", (project_id,))
        known = set()
        for position, record in enumerate(records):
            if record is None:
                continue
            data = json.dumps(record, ensure_ascii=False)
            row = db.execute(
                "SELECT id, state, data FROM sources WHERE project_id = ? AND key = ?", (project_id, _key(record))
            ).fetchone()
            if row is None:
                source_id = db.execute(
                    "INSERT INTO sources (project_id, key, position, data) VALUES (?, ?, ?, ?)",
                    (project_id, _key(record), position, data),
                ).lastrowid
            else:
                source_id = row["id"]
                if row["state"] != "found":
                    known.add(source_id)
                    if record["check"] != "unchecked":  # A paper may have been retracted since.
                        db.execute("UPDATE sources SET data = ? WHERE id = ?", (data, source_id))
            if run.kind == "check":
                run.references[position].source_id = source_id
        run.known = len(known)
        db.execute(
            "INSERT OR REPLACE INTO research_runs (project_id, data) VALUES (?, ?)",
            (project_id, run.model_dump_json()),
        )


RIS_TYPES = {"jurnal": "JOUR", "prosiding": "CPAPER", "buku": "BOOK", "skripsi": "THES", "pracetak": "UNPB"}


def _ris(record: dict) -> str:
    first, _, last = record["pages"].partition("-")
    # A DOI that is not registered would send readers nowhere.
    doi = None if record["check"] == "unregistered" else record["doi"]
    fields = [
        ("TY", RIS_TYPES.get(record["kind"], "GEN")),
        ("TI", record["title"]),
        *(("AU", author) for author in record["authors"]),
        ("PY", record["year"]),
        ("T2", record["venue"]),
        ("VL", record["volume"]),
        ("IS", record["issue"]),
        ("SP", first.strip()),
        ("EP", last.strip()),
        ("PB", record["publisher"]),
        ("DO", doi),
        ("UR", record["url"] if doi or not record["doi"] else record["pdf_url"]),
        ("AB", record["abstract"]),
    ]
    return "".join(f"{tag}  - {value}\r\n" for tag, value in fields if value) + "ER  - \r\n\r\n"
