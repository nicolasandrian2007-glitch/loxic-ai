from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from . import ai, file_manager, jobs, sandbox
from .db import connect
from .file_manager import Category, Relevance
from .projects import find_folder, load_project

router = APIRouter(prefix="/api/projects/{project_id}/tidy", dependencies=[Depends(ai.in_project)])


class Item(BaseModel):
    id: int
    source: str
    target: str
    category: Category
    topic: str
    relevance: Relevance
    reason: str
    state: Literal["proposed", "moving", "moved", "failed", "undone"]
    error: str | None


class Plan(BaseModel):
    id: int
    root: str
    base: str
    applied_at: str | None
    items: list[Item]


class TidyStatus(BaseModel):
    ai: ai.Status
    model: str
    running: bool
    total: int
    done: int
    current: str
    error: str | None
    plans: list[Plan]


class Request(BaseModel):
    folder_id: int
    path: str = ""


class Change(BaseModel):
    category: Category
    topic: str


class Approval(BaseModel):
    """The moves the user saw and approved: item id to target."""

    moves: dict[int, str]


class UndoRequest(BaseModel):
    item_id: int | None = None


@router.get("")
def tidy_status(project_id: int) -> TidyStatus:
    with connect() as db:
        load_project(db, project_id)
    job = jobs.get("tidy", project_id)
    return TidyStatus(
        ai=ai.chat_status(),
        model=ai.CHAT_MODEL,
        running=job.running,
        total=job.total,
        done=job.done,
        current=job.current,
        error=job.error,
        plans=[Plan(**plan) for plan in file_manager.list_plans(project_id)],
    )


@router.post("", status_code=202)
def propose(project_id: int, request: Request) -> None:
    """Study the documents in one folder and propose where they belong. Moves nothing."""
    with connect() as db:
        root = find_folder(db, project_id, request.folder_id)
    base = sandbox.resolve_inside(root, request.path).relative_to(root).as_posix()
    file_manager.propose(project_id, root, "" if base == "." else base)


@router.delete("", status_code=202)
def stop(project_id: int) -> None:
    jobs.stop("tidy", project_id)


@router.patch("/{plan_id}/items/{item_id}")
def change_item(project_id: int, plan_id: int, item_id: int, change: Change) -> Plan:
    return Plan(**file_manager.change_item(project_id, plan_id, item_id, change.category, change.topic))


@router.post("/{plan_id}/apply")
def apply(project_id: int, plan_id: int, approval: Approval) -> Plan:
    return Plan(**file_manager.apply(project_id, plan_id, approval.moves))


@router.post("/{plan_id}/undo")
def undo(project_id: int, plan_id: int, request: UndoRequest) -> Plan:
    return Plan(**file_manager.undo(project_id, plan_id, request.item_id))


@router.delete("/{plan_id}", status_code=204)
def discard(project_id: int, plan_id: int) -> None:
    file_manager.discard(project_id, plan_id)
