import _winapi
import os
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def project(client):
    response = client.post("/api/projects", json={"name": "  Kualitas Air ", "doc_type": "skripsi"})
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def files_url(client, project, research):
    response = client.post(f"/api/projects/{project['id']}/folders", json={"path": str(research)})
    assert response.status_code == 201
    folder = response.json()["folders"][0]
    return f"/api/projects/{project['id']}/folders/{folder['id']}/files"


def allow(client, project, path):
    return client.post(f"/api/projects/{project['id']}/folders", json={"path": str(path)})


def test_project_is_saved(client, project):
    assert project["name"] == "Kualitas Air"
    assert client.get("/api/projects").json() == [project]


@pytest.mark.parametrize("body", [{"name": "  ", "doc_type": "skripsi"}, {"name": "a", "doc_type": "novel"}])
def test_invalid_project_is_rejected(client, body):
    assert client.post("/api/projects", json=body).status_code == 422


def test_deleting_project_keeps_user_files(client, project, files_url, research):
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(files_url).status_code == 404
    assert (research / "jurnal" / "ph-air.pdf").exists()


def test_browsing(client, files_url):
    assert [(e["name"], e["kind"]) for e in client.get(files_url).json()] == [
        ("jurnal", "folder"),
        ("Catatan.docx", "file"),
    ]
    inside = client.get(files_url, params={"path": "jurnal"}).json()
    assert [(e["name"], e["size"]) for e in inside] == [("ph-air.pdf", 5)]


@pytest.mark.parametrize(
    "path",
    ["..", "../secret", "..\\secret", "jurnal/../../secret", "/", "\\", "C:\\Windows", "C:", "//server/share",
     "\\\\?\\C:\\Windows", "jurnal:stream", "a\0b"],
)
def test_cannot_leave_the_allowed_folder(client, files_url, path):
    assert client.get(files_url, params={"path": path}).status_code == 403


@pytest.mark.parametrize("path", ["NUL", "CON", "tidak-ada", ".. /secret", ".../secret"])
def test_odd_names_reveal_nothing(client, files_url, path):
    assert client.get(files_url, params={"path": path}).status_code in (400, 403, 404)


def test_absolute_path_to_real_folder_is_refused(client, files_url, tmp_path):
    assert client.get(files_url, params={"path": str(tmp_path / "secret")}).status_code == 403


def test_link_to_outside_is_hidden_and_blocked(client, files_url, research, tmp_path):
    _winapi.CreateJunction(str(tmp_path / "secret"), str(research / "jalan-pintas"))
    assert "jalan-pintas" not in [e["name"] for e in client.get(files_url).json()]
    assert client.get(files_url, params={"path": "jalan-pintas"}).status_code == 403


def test_allowed_folder_replaced_by_link_is_blocked(client, files_url, research, tmp_path):
    shutil.rmtree(research)
    _winapi.CreateJunction(str(tmp_path / "secret"), str(research))
    assert client.get(files_url).status_code == 403


def test_folder_of_another_project_is_not_reachable(client, files_url):
    other = client.post("/api/projects", json={"name": "Lain", "doc_type": "makalah"}).json()
    folder_id = files_url.split("/")[-2]
    assert client.get(f"/api/projects/{other['id']}/folders/{folder_id}/files").status_code == 404


def test_removed_folder_is_no_longer_reachable(client, files_url, research):
    assert client.delete(files_url.removesuffix("/files")).status_code == 204
    assert client.get(files_url).status_code == 404
    assert research.exists()


def test_broad_and_system_folders_are_refused(client, project, tmp_path):
    (tmp_path / "local").mkdir()
    home = Path.home()
    too_broad = [home.anchor, home.parent, home, os.environ["SystemRoot"], os.environ["ProgramFiles"],
                 Path(os.environ["SystemRoot"]) / "System32", tmp_path / "local", tmp_path / "app-data", tmp_path]
    for path in too_broad:
        assert allow(client, project, path).status_code == 400, path


def test_invalid_folders_are_refused(client, project, research):
    assert allow(client, project, "\\\\server\\share").status_code == 400
    assert allow(client, project, "skripsi").status_code == 400
    assert allow(client, project, research / "tidak-ada").status_code == 404
    assert allow(client, project, research / "Catatan.docx").status_code == 400


def test_overlapping_folders_are_refused(client, project, research):
    assert allow(client, project, research / "jurnal").status_code == 201
    assert allow(client, project, str(research / "jurnal").upper()).status_code == 409
    assert allow(client, project, research).status_code == 409


def test_folder_dialog_returns_choice(client, monkeypatch):
    monkeypatch.setattr("app.projects.ask_for_folder", lambda: None)
    assert client.post("/api/folder-dialog").json() == {"path": None}
