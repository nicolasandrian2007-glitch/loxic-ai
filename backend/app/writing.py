import json
import re
import sqlite3
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from . import ai, citations, jobs, research, templates, word_export, writing_agent
from .chat import Source as Place
from .db import connect
from .errors import AppError
from .outline import normalise
from .projects import find_folder, load_project
from .readers.common import clean

router = APIRouter(prefix="/api/projects/{project_id}/writing", dependencies=[Depends(ai.in_project)])

Style = Literal["apa", "ieee"]
Problem = Literal["quote", "number", "support", "no_source", "unchecked", "withdrawn"]
# How each problem is written into the Word file.
DOUBTS = {
    "quote": "perlu dicek: kutipannya tidak ada di sumber",
    "number": "perlu dicek: angkanya tidak ada di sumber",
    "support": "perlu dicek: sumbernya mungkin tidak mendukung",
    "no_source": "perlu sumber",
    "unchecked": "belum diperiksa",
    "withdrawn": "sumbernya tidak lagi boleh dipakai",
}


def _one_line(text: str) -> str:
    return " ".join(clean(text).split())


Line = Annotated[str, StringConstraints(max_length=500), AfterValidator(_one_line)]
Name = Annotated[str, StringConstraints(max_length=120), AfterValidator(_one_line), StringConstraints(min_length=1)]
Wish = Annotated[str, StringConstraints(max_length=500), AfterValidator(_one_line)]


class Details(BaseModel):
    title: Line = ""
    authors: Annotated[list[Name], Field(max_length=100)] = []
    year: Annotated[int, Field(ge=1000, le=2200)] | None = None
    # The journal, book or publisher.
    venue: Line = ""


class DocumentChange(Details):
    folder_id: int
    path: str
    use: bool


class Document(Details):
    folder_id: int
    path: str
    use: bool
    kind: Literal["published", "own", "notes", "data"] | None
    # Who filled in the details: None while nobody did.
    by: Literal["ai", "paper", "user"] | None
    missing: list[str]


class PaperChoice(BaseModel):
    title: str
    abstract: bool


class ChapterPart(BaseModel):
    title: str
    level: int
    # Left to the student: it holds their own choices or data.
    own: bool


class Chapter(BaseModel):
    position: int
    title: str
    number: int | None
    sections: list[ChapterPart]
    draft_id: int | None


class Citation(BaseModel):
    apa: str
    ieee: str


class DraftSource(BaseModel):
    number: int
    title: str
    citation: Citation
    # A passage in a file, or else a paper known by its abstract.
    place: Place | None
    url: str | None


class Sentence(BaseModel):
    id: int
    text: str
    source: int | None
    quote: str
    problem: Problem | None
    # The user looked at the problem and takes responsibility for the sentence.
    confirmed: bool
    notes: list[Literal["secondary", "copied"]]


class DraftSection(BaseModel):
    title: str
    level: int
    numbered: bool
    by_ai: bool
    state: Literal["text", "empty", "own", "heading"]
    contents: list[str]
    missing: list[str]
    paragraphs: list[list[Sentence]]


class Draft(BaseModel):
    id: int
    document: str
    title: str
    number: int | None
    mode: research.Mode
    sections: list[DraftSection]
    sources: list[DraftSource]
    references: dict[Style, list[str]]
    sentences: int
    # Sentences that still need a source or a look by the user.
    open: int


class Writing(BaseModel):
    ai: ai.Status
    model: str
    running: bool
    step: str
    done: int
    total: int
    error: str | None
    mode: research.Mode
    has_template: bool
    # How the draft will look in Word, so that the screen can show it the same way.
    numbering: str
    font: str
    document: str
    chapters: list[Chapter]
    documents: list[Document]
    papers: list[PaperChoice]
    # Approved papers that may not be used, because an objection came up since.
    held_back: list[str]
    drafts: list[Draft]


class NewDraft(BaseModel):
    chapter: int
    document: Annotated[str, StringConstraints(max_length=300), AfterValidator(_one_line), StringConstraints(min_length=2)]
    wish: Wish = ""


class Rewrite(BaseModel):
    wish: Wish = ""


class SentenceChange(BaseModel):
    action: Literal["check", "confirm", "delete"]
    # With "check": the new wording, if the user changed it.
    text: Annotated[str, StringConstraints(max_length=1000), AfterValidator(_one_line), StringConstraints(min_length=3)] | None = None


@router.get("")
def show(project_id: int) -> Writing:
    # Asked first: a result is stored before its job ends, so a finished job means it is below.
    job = jobs.get("writing", project_id)
    state = {"running": job.running, "step": job.current, "done": job.done, "total": job.total, "error": job.error}
    with connect() as db:
        project = load_project(db, project_id)
        template = templates._load(db, project_id, "current")
        material = _Material(db, project_id)
        drafts = [_draft(db, row, material) for row in _drafts(db, project_id)]
        made = {row["chapter"]: row["id"] for row in _drafts(db, project_id)}
    chapters = writing_agent.chapters(template.model_dump()["sections"]) if template else []
    chat = ai.chat_status()
    return Writing(
        ai=chat if chat != "ready" else ai.status(ai.SEARCH_MODEL),
        model=ai.CHAT_MODEL if chat == "no_model" else ai.SEARCH_MODEL,
        **state,
        mode=material.mode,
        has_template=template is not None,
        numbering=template.numbering if template else "bab",
        font=template.format.font if template else "Times New Roman",
        document=template.title if template and template.title else project.name,
        chapters=[Chapter(**{**chapter, "draft_id": made.get(normalise(chapter["title"]))}) for chapter in chapters],
        documents=material.documents(),
        papers=[PaperChoice(title=paper["title"], abstract=bool(paper["abstract"])) for paper in material.papers.values()],
        held_back=[paper["title"] for paper in material.held_back],
        drafts=drafts,
    )


class _Material:
    """The documents and papers of a project, and which of them drafts may use."""

    def __init__(self, db: sqlite3.Connection, project_id: int):
        self.project_id = project_id
        self.mode, self.papers, self.held_back = research.for_writing(db, project_id)
        rows = db.execute(
            "SELECT i.folder_id, i.path, i.size, i.modified_ns, d.data, d.size AS then_size, d.modified_ns AS then_ns "
            "FROM indexed_files i JOIN folders f ON f.id = i.folder_id "
            "LEFT JOIN document_details d ON d.folder_id = i.folder_id AND d.path = i.path "
            "WHERE f.project_id = ? ORDER BY i.path",
            (project_id,),
        ).fetchall()
        self.states = {(row["folder_id"], row["path"]): (row["size"], row["modified_ns"]) for row in rows}
        self.details: dict[tuple[int, str], dict] = {}
        self.unread: list[tuple[int, str]] = []
        for row in rows:
            file = row["folder_id"], row["path"]
            known = json.loads(row["data"]) if row["data"] else None
            if known:
                self.details[file] = known
            # What the user typed is kept when the file changes.
            if not known or (known["by"] != "user" and (row["then_size"], row["then_ns"]) != self.states[file]):
                self.unread.append(file)

    def documents(self) -> list[Document]:
        found = []
        for folder_id, path in self.states:
            known = self.details.get((folder_id, path))
            shown = known or {"use": False, "kind": None, "by": None}
            lacking = citations.missing(known) if known else []
            found.append(Document(**{**shown, "folder_id": folder_id, "path": path, "missing": lacking}))
        return found

    def skipped(self) -> set[tuple[int, str]]:
        return {file for file in self.states if not self.details.get(file, {}).get("use")}

    def read_all(self, job: jobs.Job) -> bool:
        """Find out who wrote the documents that are new or changed. False when stopped."""
        unread, job.total, job.done = self.unread, len(self.unread), 0
        for file in unread:
            if job.stop.is_set():
                return False
            job.hand_to("file_manager", f"Membaca data sitasi {file[1]}")
            details = writing_agent.read_details(self.project_id, *file, list(self.papers.values()))
            with connect() as db:
                if not _save_details(db, file, self.states[file], details):
                    continue  # The folder was withdrawn meanwhile.
            self.details[file] = details
            job.done += 1
        self.unread = []
        return True

    def library(self) -> writing_agent.Library:
        # The full text says more than the abstract of the same paper.
        read = {normalise(self.details[file]["title"]) for file in self.states if self.details.get(file, {}).get("use")}
        papers = {key: paper for key, paper in self.papers.items() if normalise(paper["title"]) not in read}
        return writing_agent.Library(self.project_id, self.mode, self.skipped(), papers)

    def cited(self, source: dict) -> dict:
        """The current citation details of a source; the ones from back then if it is gone."""
        if source.get("paper"):
            return {**_plain(self.papers.get(source["paper"], source["details"])), "file": ""}
        details = self.details.get((source["folder_id"], source["path"]), source["details"])
        return {**_plain(details), "file": source["path"].rsplit("/", 1)[-1]}

    def allows(self, source: dict) -> bool:
        if source.get("paper"):
            return source["paper"] in self.papers
        return bool(self.details.get((source["folder_id"], source["path"]), {}).get("use"))


def _plain(details: dict) -> dict:
    return {key: details.get(key) or ("" if key not in ("authors", "year") else [] if key == "authors" else None)
            for key in writing_agent.DETAILS}  # fmt: skip


def _save_details(db: sqlite3.Connection, file: tuple[int, str], state: tuple[int, int], details: dict) -> bool:
    if db.execute("SELECT 1 FROM folders WHERE id = ?", (file[0],)).fetchone() is None:
        return False
    db.execute(
        "INSERT OR REPLACE INTO document_details VALUES (?, ?, ?, ?, ?)",
        (*file, *state, json.dumps(details, ensure_ascii=False)),
    )
    return True


# Documents


@router.post("/documents/read", status_code=202)
def read_documents(project_id: int) -> None:
    """Read who wrote each document. The user can look at it before anything is drafted."""
    with connect() as db:
        load_project(db, project_id)
        material = _Material(db, project_id)
    ai.require_chat()

    def work(job: jobs.Job) -> None:
        writing_agent.load_model(job)
        material.read_all(job)
        job.tab = "tulis"

    jobs.start("writing", project_id, work, "Membaca data sitasi")


@router.put("/documents")
def change_document(project_id: int, change: DocumentChange) -> Document:
    with connect() as db:
        find_folder(db, project_id, change.folder_id)
        material = _Material(db, project_id)
        file = change.folder_id, change.path
        if file not in material.states:
            raise AppError(404, "Dokumen ini belum dibaca. Buka tab Dokumen, lalu klik “Baca dokumen”.")
        known = material.details.get(file, {"kind": None, "by": None})
        typed = {"title": change.title, "authors": change.authors, "year": change.year, "venue": change.venue}
        before = _plain(known)
        # Only switching a document on or off does not make the details the user's own.
        same = all(before[key] == value for key, value in typed.items())
        data = {**known, "use": change.use} if same and known["by"] else {**known, **typed, "use": change.use, "by": "user"}
        _save_details(db, file, material.states[file], data)
    return Document(**{**data, "folder_id": file[0], "path": file[1], "missing": citations.missing(data)})


# Drafts


@router.post("/drafts", status_code=202)
def write(project_id: int, new: NewDraft) -> None:
    """Draft one chapter. An earlier draft of it stays until the new one is finished."""
    work, title = prepare_draft(project_id, new)
    jobs.start("writing", project_id, work, title)


def prepare_draft(project_id: int, new: NewDraft) -> tuple[Callable[[jobs.Job], None], str]:
    with connect() as db:
        load_project(db, project_id)
        template = templates._load(db, project_id, "current")
        material = _Material(db, project_id)
    if template is None:
        raise AppError(409, "Pilih template dahulu di tab Template, supaya susunan babnya diketahui.")
    found = writing_agent.chapters(template.model_dump()["sections"])
    chapter = next((chapter for chapter in found if chapter["position"] == new.chapter), None)
    if chapter is None:
        raise AppError(404, "Bab ini tidak bisa ditulis dari sumber. Muat ulang halaman, lalu pilih bab lain.")
    _require_material(material)
    writing_agent.require_ready()

    def work(job: jobs.Job) -> None:
        writing_agent.load_model(job)
        if not material.read_all(job):
            return
        _require_material(material)
        job.done = 0
        known = [details["title"] or path for (_, path), details in material.details.items() if details["use"]]
        known += [paper["title"] for paper in material.papers.values()]
        library = material.library()
        result = writing_agent.draft(new.document, chapter["sections"], new.wish, known, library, job)
        if result is None:
            return
        if not any(section["state"] == "text" for section in result["sections"]):
            raise AppError(
                422,
                "Tidak ada sumber yang cocok untuk bab ini, jadi tidak ada yang ditulis. Tambahkan dokumen atau "
                "setujui sumber baru, lalu coba lagi.",
            )
        data = {
            "document": new.document, "title": chapter["title"], "number": chapter["number"],
            "mode": material.mode, "sections": result["sections"],
        }  # fmt: skip
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
                return  # Deleted while the draft was being written.
            key = normalise(chapter["title"])
            db.execute("DELETE FROM drafts WHERE project_id = ? AND chapter = ?", (project_id, key))
            draft_id = db.execute(
                "INSERT INTO drafts (project_id, chapter, data) VALUES (?, ?, ?)", (project_id, key, "{}")
            ).lastrowid
            _save(db, draft_id, data, result["sources"], material)
            row = db.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            made = _draft(db, row, material)
        job.notes.append(f"{made.sentences} kalimat, {made.open} belum terbukti")
        job.tab = "tulis"

    return work, f"Menyusun draf {chapter['title']}"


def _require_material(material: _Material) -> None:
    usable = any(details["use"] for details in material.details.values())
    if not (usable or material.unread or any(paper["abstract"] for paper in material.papers.values())):
        raise AppError(
            409,
            "Belum ada sumber yang bisa dipakai. Baca dokumen di tab Dokumen, aktifkan dokumennya di daftar sumber, "
            "atau setujui sumber di tab Sumber.",
        )


@router.post("/drafts/{draft_id}/sections/{position}", status_code=202)
def rewrite(project_id: int, draft_id: int, position: int, request: Rewrite) -> None:
    """Write one section of a draft again, with the student's wish if there is one."""
    with connect() as db:
        data, sources = _load(db, project_id, draft_id)
        material = _Material(db, project_id)
    sections = data["sections"]
    if not 0 <= position < len(sections) or sections[position]["state"] not in ("text", "empty"):
        raise AppError(404, "Bagian ini tidak bisa ditulis ulang.")
    writing_agent.require_ready()

    def work(job: jobs.Job) -> None:
        writing_agent.load_model(job)
        if not material.read_all(job):
            return
        _require_material(material)
        job.total, job.done = 1, 0
        old = sections[position]
        others = [s for n, section in enumerate(sections) if n != position for p in section["paragraphs"] for s in p]
        text = _text(data, sources)
        text.used = {point for sentence in others for point in writing_agent.points_of(sentence)}
        part = {**old, "open": False}
        job.hand_to("writing", f"Merencanakan {old['title']}")
        plan = writing_agent._plan(data["document"], part, request.wish, [])
        blank = writing_agent.blank_section(part)
        new = writing_agent.write_section(
            data["document"], blank, plan["queries"], request.wish, material.library(), text, job
        )
        if new is None:
            return
        if new["state"] == "empty" and old["state"] == "text":
            raise AppError(422, "Tidak ada sumber yang cocok dengan arahan ini. Bagian yang lama tidak diubah.")
        sections[position] = new
        _update(project_id, draft_id, data, text.sources, material)
        job.tab = "tulis"

    jobs.start("writing", project_id, work, f"Menulis ulang {sections[position]['title']}")


@router.post("/drafts/{draft_id}/sentences/{sentence_id}", status_code=202)
def change_sentence(project_id: int, draft_id: int, sentence_id: int, change: SentenceChange) -> None:
    """Check a sentence again (after changing it, if there is a text), confirm it, or delete it."""
    if change.action == "check":
        writing_agent.require_ready()
    with jobs.exclusive(), connect() as db:  # Not while a job is writing this draft.
        db.execute("BEGIN IMMEDIATE")
        data, sources = _load(db, project_id, draft_id)
        section, paragraph, place = _find(data, sentence_id)
        sentence = paragraph[place]
        if change.action == "delete":
            del paragraph[place]
            section["paragraphs"] = [part for part in section["paragraphs"] if part]
            if not section["paragraphs"]:
                section["state"] = "empty"
        elif change.action == "confirm":
            sentence["confirmed"] = True
        else:
            if change.text and change.text != sentence["text"]:
                sentence.update(text=change.text, problem="unchecked", notes=[])
            sentence["confirmed"] = False
        db.execute("UPDATE drafts SET data = ? WHERE id = ?", (json.dumps(data, ensure_ascii=False), draft_id))
        material = _Material(db, project_id)
    if change.action != "check":
        return

    def work(job: jobs.Job) -> None:
        writing_agent.load_model(job)
        job.hand_to("research", "Memeriksa kalimat")
        text = _text(data, sources)
        old = sentence
        if old["source"] and not material.allows(sources[old["source"] - 1]):
            old = {**old, "source": None, "quote": ""}
        paragraph[place] = writing_agent.recheck(old, text, material.library())
        _update(project_id, draft_id, data, text.sources, material)
        job.tab = "tulis"

    jobs.start("writing", project_id, work, "Memeriksa satu kalimat")


@router.delete("/drafts/{draft_id}", status_code=204)
def delete(project_id: int, draft_id: int) -> None:
    with jobs.exclusive(), connect() as db:
        db.execute("DELETE FROM drafts WHERE id = ? AND project_id = ?", (draft_id, project_id))


@router.delete("/job", status_code=202)
def stop(project_id: int) -> None:
    jobs.stop("writing", project_id)


@router.get("/drafts/{draft_id}/docx")
def export(project_id: int, draft_id: int, style: Style = "apa") -> Response:
    """The draft as a Word file. The browser saves it; no project folder is written to."""
    with connect() as db:
        _load(db, project_id, draft_id)
        row = db.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        draft = _draft(db, row, _Material(db, project_id))
        template = templates._load(db, project_id, "current")
    if template is None:
        raise AppError(409, "Pilih template dahulu di tab Template.")
    marks = {source.number: getattr(source.citation, style) for source in draft.sources}
    head = {"title": draft.title, "level": 1, "numbered": draft.number is not None, "paragraphs": []}
    head["note"] = (
        "Draf ini disusun AI dari sumber yang Anda pilih. Baca setiap sumber dan tulis ulang dengan kata-kata Anda "
        "sendiri. Kalimat berwarna kuning belum terbukti. Hapus catatan ini setelah selesai."
    )
    sections = [head]
    for section in draft.sections:
        text = [
            [(_with_mark(s.text, marks.get(s.source)), "" if _settled(s) else DOUBTS[s.problem]) for s in paragraph]
            for paragraph in section.paragraphs
        ]
        if section.level == 1:  # The chapter itself is the only section.
            head["paragraphs"], head["note"] = text, f"{head['note']} {_note(section)}".strip()
        else:
            sections.append({**section.model_dump(include={"title", "level", "numbered"}), "note": _note(section), "paragraphs": text})
    name = f"draf-bab-{draft.number}" if draft.number and template.numbering == "bab" else f"draf-{normalise(draft.title)}"
    name = re.sub(r"[^a-z0-9]+", "-", name).strip("-")
    return Response(
        word_export.build_draft(template.model_dump(), draft.number, sections, draft.references[style]),
        media_type=templates.DOCX,
        headers={"Content-Disposition": f'attachment; filename="{name}.docx"'},
    )


def _note(section: DraftSection) -> str:
    if section.state == "own":
        return "Tulis sendiri: bagian ini berisi keputusan atau data Anda. " + "; ".join(section.contents)
    if section.state == "empty":
        return "Belum ada sumber yang cocok untuk bagian ini."
    return f"Mungkin belum dibahas: {'; '.join(section.missing)}" if section.missing else ""


def _with_mark(text: str, mark: str | None) -> str:
    """The citation belongs before the full stop."""
    return f"{text.rstrip(' .')} {mark}." if mark else text


def _settled(sentence: Sentence) -> bool:
    return sentence.problem is None or (sentence.confirmed and sentence.problem != "withdrawn")


# Storing drafts


def _drafts(db: sqlite3.Connection, project_id: int) -> list[sqlite3.Row]:
    return db.execute("SELECT * FROM drafts WHERE project_id = ? ORDER BY id DESC", (project_id,)).fetchall()


def _load(db: sqlite3.Connection, project_id: int, draft_id: int) -> tuple[dict, list[dict]]:
    row = db.execute("SELECT data FROM drafts WHERE id = ? AND project_id = ?", (draft_id, project_id)).fetchone()
    if row is None:
        raise AppError(404, "Draf ini sudah tidak ada.")
    rows = db.execute("SELECT * FROM draft_sources WHERE draft_id = ? ORDER BY number", (draft_id,))
    return json.loads(row["data"]), [_stored(source) for source in rows]


def _stored(row: sqlite3.Row) -> dict:
    data = json.loads(row["data"])
    if row["paper"]:
        return {**data, "paper": row["paper"], "path": data["details"]["title"]}
    return {**data, "folder_id": row["folder_id"], "path": row["path"]}


def _save(db: sqlite3.Connection, draft_id: int, data: dict, sources: list[dict], material: _Material) -> None:
    db.execute("UPDATE drafts SET data = ? WHERE id = ?", (json.dumps(data, ensure_ascii=False), draft_id))
    db.execute("DELETE FROM draft_sources WHERE draft_id = ?", (draft_id,))
    for number, source in enumerate(sources, start=1):
        kept = {key: source[key] for key in ("text", *PLACE) if source.get(key) is not None}
        details = source.get("details")
        if details is None:
            key = (source.get("folder_id"), source["path"])
            details = material.papers[source["paper"]] if source.get("paper") else material.details[key]
        kept["details"] = {**_plain(details), "url": details.get("url")}
        file = (None, None) if source.get("paper") else (source["folder_id"], source["path"])
        db.execute(
            "INSERT INTO draft_sources VALUES (?, ?, ?, ?, ?, ?)",
            (draft_id, number, *file, source.get("paper"), json.dumps(kept, ensure_ascii=False)),
        )


PLACE = ("start", "page", "page_label", "section", "sheet", "sheet_name", "first_row")


def _update(project_id: int, draft_id: int, data: dict, sources: list[dict], material: _Material) -> None:
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM drafts WHERE id = ? AND project_id = ?", (draft_id, project_id)).fetchone():
            _save(db, draft_id, data, sources, material)


def _text(data: dict, sources: list[dict]) -> writing_agent.Text:
    ids = [sentence["id"] for section in data["sections"] for part in section["paragraphs"] for sentence in part]
    return writing_agent.Text(sources, next_id=max(ids, default=0) + 1)


def _find(data: dict, sentence_id: int) -> tuple[dict, list[dict], int]:
    for section in data["sections"]:
        for paragraph in section["paragraphs"]:
            for place, sentence in enumerate(paragraph):
                if sentence["id"] == sentence_id:
                    return section, paragraph, place
    raise AppError(404, "Kalimat ini sudah tidak ada di draf.")


def open_sentences(db: sqlite3.Connection, project_id: int) -> list[tuple[str, int]]:
    """Per draft, how many sentences still need a source or a look."""
    rows = _drafts(db, project_id)
    if not rows:
        return []
    material = _Material(db, project_id)
    drafts = [_draft(db, row, material) for row in rows]
    return [(draft.title, draft.open) for draft in drafts if draft.open]


def _draft(db: sqlite3.Connection, row: sqlite3.Row, material: _Material) -> Draft:
    data, sources = _load(db, row["project_id"], row["id"])
    sentences = [s for section in data["sections"] for paragraph in section["paragraphs"] for s in paragraph]
    # Number the sources in the order the reader meets them; ones no longer used drop out.
    order = list(dict.fromkeys(s["source"] for s in sentences if s["source"]))
    for sentence in sentences:
        if sentence["source"]:
            if not material.allows(sources[sentence["source"] - 1]):
                sentence["problem"] = "withdrawn"
            sentence["source"] = order.index(sentence["source"]) + 1
    works = [material.cited(sources[number - 1]) for number in order]
    cited = citations.cite(works)
    shown = []
    for number, (old, work, mark) in enumerate(zip(order, works, cited["marks"], strict=True), start=1):
        source = sources[old - 1]
        place = None
        if not source.get("paper"):
            where = {key: source[key] for key in PLACE if key in source}
            root = db.execute("SELECT 1 FROM folders WHERE id = ?", (source["folder_id"],)).fetchone()
            place = Place(number=number, folder_id=source["folder_id"], path=source["path"], available=root is not None, **where)
        url = source["details"].get("url")
        shown.append(DraftSource(number=number, title=work["title"], citation=Citation(**mark), place=place, url=url))
    draft = Draft(**data, id=row["id"], sources=shown, references=cited["references"], sentences=len(sentences), open=0)
    draft.open = sum(not _settled(s) for section in draft.sections for paragraph in section.paragraphs for s in paragraph)
    return draft
