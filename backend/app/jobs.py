"""Long work in the background. Only one job runs at a time: they share one GPU.

A job also keeps what each agent did, step by step. The Agent Office shows that live, and
afterwards from the database.
"""

import json
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import ai
from .db import connect
from .errors import AppError

# Which agent does the work of a job, unless it says otherwise.
AGENTS = {"index": "file_manager", "tidy": "file_manager", "chat": "manager", "template": "template",
          "research": "research", "writing": "writing", "office": "manager"}  # fmt: skip
STEPS_KEPT = 200
TASKS_KEPT = 50


@dataclass
class Job:
    total: int = 0
    done: int = 0
    error: str | None = None
    running: bool = True
    stop: threading.Event = field(default_factory=threading.Event)
    title: str = ""
    # Who is busy now, and what to put before a step that is only a file name.
    agent: str = "manager"
    verb: str = ""
    # What came out of it, for the user.
    notes: list[str] = field(default_factory=list)
    # The tab where the result is.
    tab: str | None = None
    # Stopped on purpose until the user approved something.
    paused: bool = False
    steps: list[dict] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    _current: str = ""

    @property
    def current(self) -> str:
        return self._current

    @current.setter
    def current(self, text: str) -> None:
        self._current = text
        step = {"agent": self.agent, "text": f"{self.verb}{text}"}
        if text and (not self.steps or {key: self.steps[-1][key] for key in step} != step):
            self.steps.append({**step, "at": time.time()})
            del self.steps[:-STEPS_KEPT]

    def hand_to(self, agent: str, step: str = "", verb: str = "") -> None:
        """Another agent goes on with the same job."""
        self.agent, self.verb = agent, verb
        if step:
            self.current = step


IDLE = Job(running=False)
_jobs: dict[tuple[str, int], Job] = {}
_lock = threading.Lock()


def _reserve(kind: str, project_id: int) -> Job:
    with _lock:
        if any(job.running for job in _jobs.values()):
            raise AppError(409, "LOXIC.AI masih mengerjakan tugas lain. Tunggu sampai selesai.")
        job = _jobs[kind, project_id] = Job()
        return job


def start(kind: str, project_id: int, work: Callable[[Job], None], title: str = "", verb: str = "") -> None:
    job = _reserve(kind, project_id)
    job.title, job.agent, job.verb = title, AGENTS[kind], verb
    threading.Thread(target=_run, args=(project_id, job, work), daemon=True).start()


@contextmanager
def exclusive() -> Iterator[None]:
    """Keep background jobs away while files are being moved."""
    job = _reserve("exclusive", 0)
    try:
        yield
    finally:
        job.running = False


def get(kind: str, project_id: int) -> Job:
    return _jobs.get((kind, project_id), IDLE)


def running() -> tuple[int, Job] | None:
    """The job that is busy now, with its project."""
    with _lock:
        return next(((project, job) for (_, project), job in _jobs.items() if job.running and job.title), None)


def stop(kind: str, project_id: int) -> None:
    if job := _jobs.get((kind, project_id)):
        job.stop.set()


def _run(project_id: int, job: Job, work: Callable[[Job], None]) -> None:
    ai.begin(project_id, job.stop, job.notes)
    try:
        work(job)
    except AppError as error:
        job.error = error.message
    except Exception:
        job.error = "Tugas berhenti karena kesalahan tak terduga. Coba lagi."
        raise
    finally:
        try:
            _remember(project_id, job)
        finally:
            job.running = False


def _remember(project_id: int, job: Job) -> None:
    if not job.title:
        return
    if job.error:
        state = "failed"
    elif job.stop.is_set():
        state = "stopped"
    else:
        state = "paused" if job.paused else "done"
    note = job.error or "; ".join(job.notes)
    with connect() as db:
        if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone() is None:
            return  # Deleted while the job was running.
        db.execute(
            "INSERT INTO agent_tasks (project_id, title, state, note, tab, started, seconds, steps) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (project_id, job.title, state, note, job.tab, job.started, time.time() - job.started,
             json.dumps(job.steps, ensure_ascii=False)),
        )
        db.execute(
            "DELETE FROM agent_tasks WHERE project_id = ? AND id NOT IN "
            "(SELECT id FROM agent_tasks WHERE project_id = ? ORDER BY id DESC LIMIT ?)",
            (project_id, project_id, TASKS_KEPT),
        )


def history(db: sqlite3.Connection, project_id: int) -> list[dict]:
    rows = db.execute("SELECT * FROM agent_tasks WHERE project_id = ? ORDER BY id DESC LIMIT 20", (project_id,))
    return [{**dict(row), "steps": json.loads(row["steps"])} for row in rows]
