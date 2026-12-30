"""API: keys of online AI services, and which projects may use them."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import ai, catalogs, cloud, downloads, vault
from .db import connect
from .errors import AppError
from .projects import load_project

router = APIRouter(prefix="/api")

Service = Literal["groq", "openrouter", "gemini"]
AGREE_FIRST = "Setujui dahulu bahwa isi dokumen proyek ini boleh dikirim."


class Key(BaseModel):
    key: str = Field(max_length=1000)


class Usage(BaseModel):
    service: str
    model: str
    requests: int
    today: int
    tokens_in: int
    tokens_out: int
    # US dollars, as if the account were a paid one. None if the price is not known.
    cost: float | None


class Download(BaseModel):
    running: bool
    model: str
    done: int
    total: int
    error: str | None


class Overview(BaseModel):
    # Both models: one searches, the other answers.
    local: ai.Status
    local_models: list[str]
    missing: list[str]
    download: Download
    # The last characters of each saved key.
    keys: dict[str, str]
    usage: list[Usage]


class CloudModel(BaseModel):
    id: str
    name: str
    free: bool
    price_in: float | None
    price_out: float | None


class Chosen(BaseModel):
    service: Service
    model: str = Field(min_length=1, max_length=200)


class NewChoice(Chosen):
    agreed: bool = False


class ProjectAi(BaseModel):
    cloud: Chosen | None
    keys: list[str]


@router.get("/ai")
def overview() -> Overview:
    missing = downloads.missing()
    now = downloads.show()
    return Overview(
        local="no_ollama" if missing is None else "no_model" if missing else "ready",
        local_models=list(downloads.MODELS),
        missing=missing or [],
        download=Download(**{name: getattr(now, name) for name in Download.model_fields}),
        keys=vault.endings(),
        usage=cloud.usage(),
    )


@router.post("/ai/download", status_code=202)
def download_models() -> None:
    downloads.start()


@router.delete("/ai/download", status_code=202)
def stop_download() -> None:
    downloads.stop()


@router.put("/ai/keys/{service}", status_code=204)
def save_key(service: Service | Literal["openalex"], new: Key) -> None:
    key = vault.clean(new.key)
    if service == "openalex":
        catalogs.check_key(key)
    else:
        cloud.check_key(service, key)
    vault.save(service, key)


@router.delete("/ai/keys/{service}", status_code=204)
def delete_key(service: Service | Literal["openalex"]) -> None:
    cloud.forget(service)


@router.get("/ai/services/{service}/models")
def models(service: Service) -> list[CloudModel]:
    return [CloudModel(**{name: getattr(model, name) for name in CloudModel.model_fields}) for model in cloud.models(service)]


@router.get("/projects/{project_id}/ai")
def show(project_id: int) -> ProjectAi:
    with connect() as db:
        load_project(db, project_id)
    choice = cloud.choice_of(project_id)
    return ProjectAi(
        cloud=Chosen(service=choice.service, model=choice.model) if choice else None,
        keys=[service for service in cloud.SERVICES if service in vault.endings()],
    )


@router.put("/projects/{project_id}/ai", status_code=204)
def allow(project_id: int, new: NewChoice) -> None:
    with connect() as db:
        load_project(db, project_id)
    if not new.agreed:
        raise AppError(422, AGREE_FIRST)
    model = next((model for model in cloud.models(new.service) if model.id == new.model), None)
    if model is None:
        raise AppError(422, "Model ini tidak tersedia lagi. Pilih yang lain.")
    cloud.allow(project_id, cloud.Choice(new.service, model.id, model.thinks))


@router.delete("/projects/{project_id}/ai", status_code=204)
def only_local(project_id: int) -> None:
    cloud.disallow(project_id)
