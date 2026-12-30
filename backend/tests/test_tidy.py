import os

import pytest

from app import ai, sandbox
from app.errors import AppError
from app.file_manager import clean_topic

from .samples import make_pdf
from .test_search import fake_ai, read_all, search  # noqa: F401


@pytest.fixture
def answers(monkeypatch, fake_ai):  # noqa: F811
    """What the model says about each file name."""
    found = {}

    def answer(_instructions, question, _format, **_):
        name = next(name for name in found if f'"{name}"' in question)
        category, topic = found[name]
        return {"category": category, "topic": topic, "relevance": "relevan", "reason": "Alasan."}

    monkeypatch.setattr(ai, "ask_json", answer)
    return found


@pytest.fixture
def project(client, research, answers):
    (research / "Catatan.docx").unlink()
    make_pdf(research / "sensor.pdf", ["Kalibrasi sensor pH"])
    (research / "ukur.csv").write_text("Lokasi;pH\nHulu;7,1\n")
    (research / "foto.jpg").write_bytes(b"x")
    answers.update({"sensor.pdf": ("metode", "Sensor pH"), "ukur.csv": ("dataset", "sensor ph")})
    created = client.post("/api/projects", json={"name": "Air", "doc_type": "skripsi"}).json()
    return client.post(f"/api/projects/{created['id']}/folders", json={"path": str(research)}).json()


def url_of(project):
    return f"/api/projects/{project['id']}/tidy"


def propose(client, project, path=""):
    answer = client.post(url_of(project), json={"folder_id": project["folders"][0]["id"], "path": path})
    assert answer.status_code == 202, answer.text
    while (status := client.get(url_of(project)).json())["running"]:
        pass
    assert status["error"] is None
    return status["plans"][0]


def apply(client, project, plan, only=None):
    moves = {item["id"]: item["target"] for item in plan["items"] if only is None or item["source"] in only}
    return client.post(f"{url_of(project)}/{plan['id']}/apply", json={"moves": moves})


def files(folder):
    return sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*"))


METHOD, DATA = "Referensi Metode/Sensor pH/sensor.pdf", "Dataset/Sensor pH/ukur.csv"


def test_proposal_moves_nothing(client, project, research):
    before = files(research)
    plan = propose(client, project)
    assert {item["source"]: item["target"] for item in plan["items"]} == {"sensor.pdf": METHOD, "ukur.csv": DATA}
    assert files(research) == before


def test_approved_files_move_and_undo_restores_everything(client, project, research):
    before = files(research)
    plan = apply(client, project, propose(client, project)).json()
    assert {item["state"] for item in plan["items"]} == {"moved"}
    assert (research / METHOD).is_file() and (research / DATA).is_file()
    assert (research / "foto.jpg").exists() and (research / "jurnal" / "ph-air.pdf").exists()

    undone = client.post(f"{url_of(project)}/{plan['id']}/undo", json={}).json()
    assert {item["state"] for item in undone["items"]} == {"undone"}
    assert files(research) == before
    assert client.post(f"{url_of(project)}/{plan['id']}/undo", json={}).status_code == 409


def test_only_checked_files_move_and_one_can_be_undone(client, project, research):
    plan = apply(client, project, propose(client, project), only=["ukur.csv"]).json()
    assert (research / "sensor.pdf").exists() and (research / DATA).exists()
    item = next(item for item in plan["items"] if item["state"] == "moved")
    client.post(f"{url_of(project)}/{plan['id']}/undo", json={"item_id": item["id"]})
    assert (research / "ukur.csv").exists() and not (research / "Dataset").exists()


def test_undo_keeps_folders_the_user_made_or_uses(client, project, research):
    (research / "Dataset").mkdir()
    plan = apply(client, project, propose(client, project)).json()
    (research / "Referensi Metode" / "milik saya.txt").write_text("x")
    client.post(f"{url_of(project)}/{plan['id']}/undo", json={})
    assert (research / "Dataset").is_dir()
    assert (research / "Referensi Metode" / "milik saya.txt").exists()


def test_what_moves_is_exactly_what_was_shown(client, project, research):
    plan = propose(client, project)
    item = plan["items"][0]
    client.patch(
        f"{url_of(project)}/{plan['id']}/items/{item['id']}", json={"category": "teori", "topic": "../../Keluar"}
    )
    assert apply(client, project, plan).status_code == 409  # The shown target is out of date.
    assert apply(client, project, {**plan, "items": []}).status_code == 409
    assert (research / "sensor.pdf").exists()
    fresh = client.get(url_of(project)).json()["plans"][0]
    assert fresh["items"][0]["target"] == "Referensi Teori/Keluar/sensor.pdf"


def test_nothing_is_overwritten(client, project, research):
    plan = propose(client, project)
    (research / "Dataset" / "Sensor pH").mkdir(parents=True)
    (research / DATA).write_text("milik pengguna")
    states = {item["source"]: item["state"] for item in apply(client, project, plan).json()["items"]}
    assert states == {"sensor.pdf": "moved", "ukur.csv": "failed"}
    assert (research / DATA).read_text() == "milik pengguna" and (research / "ukur.csv").exists()

    (research / "sensor.pdf").write_text("file baru")
    undone = client.post(f"{url_of(project)}/{plan['id']}/undo", json={}).json()
    assert "nama yang sama" in undone["items"][0]["error"]
    assert (research / "sensor.pdf").read_text() == "file baru" and (research / METHOD).exists()


def test_changed_and_open_files_stay(client, project, research):
    plan = propose(client, project)
    (research / "ukur.csv").write_text("sudah diubah")
    with (research / "sensor.pdf").open("rb"):  # Python opens files the way that blocks renaming.
        items = apply(client, project, plan).json()["items"]
    assert "sedang dibuka" in items[0]["error"] and "berubah" in items[1]["error"]
    assert (research / "sensor.pdf").exists() and (research / "ukur.csv").exists()
    assert not (research / "Referensi Metode").exists()


def test_undo_needs_access_but_survives_revoking(client, project, research):
    plan = apply(client, project, propose(client, project)).json()
    undo = f"{url_of(project)}/{plan['id']}/undo"
    client.delete(f"/api/projects/{project['id']}/folders/{project['folders'][0]['id']}")
    assert client.post(undo, json={}).status_code == 403
    client.post(f"/api/projects/{project['id']}/folders", json={"path": str(research)})
    assert client.post(undo, json={}).status_code == 200
    assert (research / "ukur.csv").exists()


def test_undo_after_a_crash_in_the_middle(client, project, research, monkeypatch):
    plan = propose(client, project)
    real = os.rename

    def crash(start, end):
        real(start, end)
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(sandbox.os, "rename", crash)
        with pytest.raises(BaseException):
            apply(client, project, plan)
    assert (research / METHOD).exists()
    client.post(f"{url_of(project)}/{plan['id']}/undo", json={})
    assert (research / "sensor.pdf").exists() and (research / "ukur.csv").exists()


def test_search_follows_moved_files(client, project):
    read_all(client, project)
    plan = apply(client, project, propose(client, project)).json()
    best = search(client, project, "kalibrasi sensor")[0]
    assert (best["path"], best["changed"]) == (METHOD, False)
    client.post(f"{url_of(project)}/{plan['id']}/undo", json={})
    assert search(client, project, "kalibrasi sensor")[0]["path"] == "sensor.pdf"


def test_unreadable_file_is_marked_uncertain(client, project, research, answers):
    make_pdf(research / "scan.pdf", [""])
    answers["scan.pdf"] = ("teori", "Air")
    item = next(item for item in propose(client, project)["items"] if item["source"] == "scan.pdf")
    assert item["relevance"] == "ragu" and "nama file" in item["reason"]


@pytest.mark.parametrize("target", ["../x.pdf", "a/../../x.pdf", "C:/x.pdf", "a:b/x.pdf", "a/x.pdf:s", "", "a/", "a/.."])
def test_move_cannot_leave_the_folder(research, tmp_path, target):
    make_pdf(research / "a.pdf", ["x"])
    before = files(tmp_path)
    with pytest.raises(AppError):
        sandbox.move_file(str(research.resolve()), "a.pdf", target)
    assert files(tmp_path) == before


def test_move_does_not_follow_links(research, tmp_path):
    import _winapi

    make_pdf(research / "a.pdf", ["x"])
    _winapi.CreateJunction(str(tmp_path / "secret"), str(research / "Dataset"))
    with pytest.raises(AppError):
        sandbox.move_file(str(research.resolve()), "a.pdf", "Dataset/Topik/a.pdf")
    assert (research / "a.pdf").exists() and files(tmp_path / "secret") == ["private.txt"]


@pytest.mark.parametrize(
    ("raw", "clean"),
    [("Kualitas Air", "Kualitas Air"), ("../..\\x", "x"), ("a/b:c*?", "a b c"), ("CON", ""), (" . ", ""), ("pH 7.", "pH 7"), ("x" * 90, "x" * 40)],
)
def test_topic_becomes_a_safe_folder_name(raw, clean):
    assert clean_topic(raw) == clean
