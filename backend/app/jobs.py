"""Long work in the background. Only one job runs at a time: they share one GPU."""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from .errors import AppError


@dataclass
class Job:
    total: int = 0
    done: int = 0
    current: str = ""
    error: str | None = None
    running: bool = True
    stop: threading.Event = field(default_factory=threading.Event)


IDLE = Job(running=False)
_jobs: dict[tuple[str, int], Job] = {}
_lock = threading.Lock()


def _reserve(kind: str, project_id: int) -> Job:
    with _lock:
        if any(job.running for job in _jobs.values()):
            raise AppError(409, "LOXIC.AI masih mengerjakan tugas lain. Tunggu sampai selesai.")
        job = _jobs[kind, project_id] = Job()
        return job


def start(kind: str, project_id: int, work: Callable[[Job], None]) -> None:
    job = _reserve(kind, project_id)
    threading.Thread(target=_run, args=(job, work), daemon=True).start()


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


def stop(kind: str, project_id: int) -> None:
    if job := _jobs.get((kind, project_id)):
        job.stop.set()


def _run(job: Job, work: Callable[[Job], None]) -> None:
    try:
        work(job)
    except AppError as error:
        job.error = error.message
    except Exception:
        job.error = "Tugas berhenti karena kesalahan tak terduga. Coba lagi."
        raise
    finally:
        job.running = False
