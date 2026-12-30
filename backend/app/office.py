"""The Agent Office: give the agents one instruction and watch them work on it.

The Academic Manager Agent reads the instruction and hands the parts to the other agents,
one after the other. It uses the same functions as the tabs, so all rules and approvals stay
the same. Where the user has to approve something first, the task pauses.
"""

import asyncio
import json
import re
import sqlite3
from pathlib import PurePosixPath
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, WebSocket
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints

from . import ai, file_manager, index, jobs, manager, research, template_agent, templates, writing, writing_agent
from .config import APP_ORIGINS
from .db import connect
from .errors import AppError
from .outline import normalise
from .projects import load_project

router = APIRouter(prefix="/api/projects/{project_id}/office", dependencies=[Depends(ai.in_project)])

Agent = Literal["manager", "file_manager", "template", "research", "writing"]
AGENTS: tuple[Agent, ...] = Agent.__args__
Tab = Literal["dokumen", "tanya", "sumber", "template", "tulis"]
REFRESH = 0.4  # Seconds between two looks at the running job.


class Instruction(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=1000)]
    # False: go on after a pause, with the sources approved so far.
    search: bool = True


class Step(BaseModel):
    agent: Agent
    text: str
    at: float


class AgentState(BaseModel):
    key: Agent
    state: Literal["working", "waiting", "idle"]
    # What it is doing, or the last thing it did.
    text: str


class Waiting(BaseModel):
    """Something that goes on only after the user looked at it."""

    agent: Agent
    text: str
    tab: Tab


class Running(BaseModel):
    title: str
    steps: list[Step]
    done: int
    total: int
    started: float
    stopping: bool


class Task(BaseModel):
    id: int
    title: str
    state: Literal["done", "paused", "stopped", "failed"]
    note: str
    tab: Tab | None
    started: float
    seconds: float
    steps: list[Step]


class Office(BaseModel):
    agents: list[AgentState]
    running: Running | None
    # Another project keeps the agents busy.
    elsewhere: bool
    waiting: list[Waiting]
    history: list[Task]


@router.get("")
def show(project_id: int) -> Office:
    with connect() as db:
        load_project(db, project_id)
        # Asked before the history: a job is stored before it stops running, so one that is
        # not busy any more is in the history. One that ends just now shows as busy once more.
        busy = jobs.running()
        history = [Task(**task) for task in jobs.history(db, project_id)]
        waiting = _waiting(db, project_id)
    here = busy[1] if busy and busy[0] == project_id else None
    running = here and Running(
        title=here.title,
        steps=[Step(**step) for step in list(here.steps)],
        done=here.done,
        total=here.total,
        started=here.started,
        stopping=here.stop.is_set(),
    )
    return Office(
        agents=[_state(agent, here, waiting, history) for agent in AGENTS],
        running=running,
        elsewhere=busy is not None and busy[0] != project_id,
        waiting=waiting,
        history=history,
    )


def _state(agent: Agent, job: jobs.Job | None, waiting: list[Waiting], history: list[Task]) -> AgentState:
    if job and job.agent == agent:
        return AgentState(key=agent, state="working", text=job.steps[-1]["text"] if job.steps else "Memulai")
    if mine := [item.text for item in waiting if item.agent == agent]:
        return AgentState(key=agent, state="waiting", text="; ".join(mine))
    steps = [step for task in reversed(history) for step in task.steps] + [Step(**step) for step in (job.steps if job else [])]
    last = next((step.text for step in reversed(steps) if step.agent == agent), "")
    return AgentState(key=agent, state="idle", text=last)


def _waiting(db: sqlite3.Connection, project_id: int) -> list[Waiting]:
    found = []
    moves = db.execute(
        "SELECT count(*) FROM tidy_items i JOIN tidy_plans p ON p.id = i.plan_id "
        "WHERE p.project_id = ? AND p.applied_at IS NULL AND i.state = 'proposed'",
        (project_id,),
    ).fetchone()[0]
    if moves:
        found.append(Waiting(agent="file_manager", text=f"Setujui usulan tempat untuk {moves} dokumen", tab="dokumen"))
    if db.execute("SELECT 1 FROM templates WHERE project_id = ? AND slot = 'imported'", (project_id,)).fetchone():
        found.append(Waiting(agent="template", text="Setujui template yang dibaca dari dokumen", tab="template"))
    papers = db.execute(
        "SELECT count(*) FROM sources WHERE project_id = ? AND state = 'found'", (project_id,)
    ).fetchone()[0]
    if papers:
        found.append(Waiting(agent="research", text=f"Pilih dari {papers} sumber yang ditemukan", tab="sumber"))
    for title, count in writing.open_sentences(db, project_id):
        found.append(Waiting(agent="writing", text=f"Periksa {count} kalimat yang belum terbukti di {title}", tab="tulis"))
    return found


@router.websocket("/live")
async def live(socket: WebSocket, project_id: int) -> None:
    """Sends the office again whenever something in it changed."""
    # The check in main.py only covers ordinary requests, and any website may open a
    # WebSocket to this computer.
    if socket.headers.get("origin") not in APP_ORIGINS:
        await socket.close(1008)
        return
    await socket.accept()
    # Finishes when the page is closed; the page itself never sends anything.
    closed = asyncio.create_task(socket.receive())
    sent = None
    try:
        while not closed.done():
            try:
                office = (await run_in_threadpool(show, project_id)).model_dump_json()
            except AppError:  # The project was deleted.
                await socket.close(1000)
                return
            if office != sent:
                await socket.send_text(office)
                sent = office
            await asyncio.wait({closed}, timeout=REFRESH)
    except RuntimeError:
        pass  # Closed while sending.
    finally:
        closed.cancel()


@router.post("", status_code=202)
def instruct(project_id: int, request: Instruction) -> None:
    with connect() as db:
        load_project(db, project_id)
    writing_agent.require_ready()
    jobs.start("office", project_id, lambda job: _work(project_id, request, job), request.text)


@router.delete("/job", status_code=202)
def stop(project_id: int) -> None:
    """Stop whatever runs in this project, after the current step."""
    busy = jobs.running()
    if busy and busy[0] == project_id:
        busy[1].stop.set()


@router.delete("/history", status_code=204)
def forget(project_id: int) -> None:
    with connect() as db:
        load_project(db, project_id)
        db.execute("DELETE FROM agent_tasks WHERE project_id = ?", (project_id,))


# Carrying out an instruction


def _work(project_id: int, request: Instruction, job: jobs.Job) -> None:
    writing_agent.load_model(job)
    if job.stop.is_set():
        return
    job.hand_to("manager", "Memahami perintah")
    files = manager.read_files(project_id)
    plan = manager.make_plan(request.text, [], files)
    if job.stop.is_set():
        return
    match plan["action"]:
        case "write":
            _draft(project_id, request, job)
        case "research":
            job.hand_to("research")
            research.prepare_search(project_id, research.Topic(topic=request.text[:300]))(job)
        case "tidy":
            _tidy(project_id, job)
        case _:
            with connect() as db:
                message = manager.add_question(db, project_id, request.text)
            manager.reply(project_id, message, request.text, job, plan)


def _tidy(project_id: int, job: jobs.Job) -> None:
    with connect() as db:
        folders = load_project(db, project_id).folders
    if len(folders) != 1:
        job.tab = "dokumen"
        raise AppError(409, "Pilih folder yang ingin dirapikan di tab Dokumen, lalu klik “Rapikan folder ini”.")
    job.hand_to("file_manager", verb="Mempelajari ")
    file_manager.prepare(project_id, folders[0].path, "")(job)


def _draft(project_id: int, request: Instruction, job: jobs.Job) -> None:
    with connect() as db:
        project = load_project(db, project_id)
        template = templates._load(db, project_id, "current")

    job.hand_to("template", "Menyiapkan susunan bab")
    library = template_agent.library()
    sections = (template.model_dump() if template else library[project.doc_type])["sections"]
    chapter = _chapter(request.text, sections)
    if template is None:
        template = templates.choose(project_id, templates.Choice(key=project.doc_type))
        job.notes.append(f"Template {template.name} dipilih karena sesuai jenis proyek, bisa diganti di tab Template")
    with connect() as db:
        exists = db.execute(
            "SELECT 1 FROM drafts WHERE project_id = ? AND chapter = ?", (project_id, normalise(chapter["title"]))
        ).fetchone()
    if exists:
        job.tab = "tulis"
        raise AppError(409, f"{chapter['title']} sudah punya draf. Supaya perubahan Anda tidak hilang, susun ulang dari tab Tulis.")

    if project.folders:
        job.hand_to("file_manager", "Memeriksa dokumen baru")
        job.verb = "Membaca "
        index.update(project_id, job)
        if job.stop.is_set():
            return
    title = template.title or project.name
    if request.search and _needs_papers(project_id):
        job.hand_to("research")
        job.done = job.total = 0
        research.prepare_search(project_id, research.Topic(topic=title[:300]))(job)
        if not job.stop.is_set():
            job.paused = True
            job.notes.append("Setujui yang cocok di tab Sumber, lalu klik Lanjutkan")
        return
    work, _ = writing.prepare_draft(
        project_id, writing.NewDraft(chapter=chapter["position"], document=title, wish=_wish(request.text))
    )
    work(job)


def _needs_papers(project_id: int) -> bool:
    """The project may use the internet, but the user has not approved any paper yet."""
    with connect() as db:
        mode, usable, _ = research.for_writing(db, project_id)
    return mode != "lokal" and not usable


_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}


def _chapter(text: str, sections: list[dict]) -> dict:
    """The chapter the user means, by its number, its title, or a section in it."""
    found = writing_agent.chapters(sections)
    said = f" {normalise('x ' + text)} "
    if match := re.search(r"\b(?:bab|chapter)\s+(\d+|[ivx]+)\b", text, re.I):
        number = int(match[1]) if match[1].isdigit() else _ROMAN.get(match[1].lower())
        if chapter := next((c for c in found if c["number"] == number), None):
            return chapter
        raise AppError(
            409, f"Bab {match[1]} tidak bisa ditulis dari sumber, karena berisi data atau keputusan Anda sendiri. {_offer(found)}"
        )
    for chapter in found:
        names = [sections[chapter["position"]], *chapter["sections"]]
        titles = {normalise(name) for part in names for name in (part["title"], *part["aliases"])}
        if any(f" {title} " in said for title in titles):
            return chapter
    raise AppError(409, f"Bab mana yang ingin ditulis? {_offer(found)}")


def _offer(chapters: list[dict]) -> str:
    if not chapters:
        return "Di template ini tidak ada bab yang bisa ditulis dari sumber."
    return "Yang bisa: " + ", ".join(f"Bab {c['number']} {c['title']}" if c["number"] else c["title"] for c in chapters) + "."


def _wish(text: str) -> str:
    """What the user asks beyond "susun draf Bab 2 Tinjauan Pustaka"."""
    match = re.search(r"[,.:;]\s*(.+)$|\b((?:tekankan|fokus|dengan|yang|khususnya|terutama)\b.+)$", text, re.I)
    return (match[1] or match[2]).strip()[:500] if match else ""
