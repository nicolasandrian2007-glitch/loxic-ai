import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from app import ai, downloads

BACKEND = Path(__file__).parents[1]


@pytest.fixture
def window(tmp_path):
    """The installed app's backend, started the way its window does it."""
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<title>LOXIC</title>")
    program = subprocess.Popen(
        [sys.executable, "-m", "app.desktop", str(tmp_path / "web")], cwd=BACKEND, text=True,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={**os.environ, "LOXIC_DATA_DIR": str(tmp_path / "data"),
                                                      "APPDATA": str(tmp_path / "r"), "LOCALAPPDATA": str(tmp_path / "l")},
    )  # fmt: skip
    yield program, program.stdout.readline().strip()
    program.kill()
    program.wait()


def test_the_window_gets_the_interface_and_its_data_at_one_address(window):
    _, address = window
    with httpx.Client(base_url=address, timeout=20, trust_env=False) as client:
        page = client.get("/")
        assert "LOXIC" in page.text
        assert page.headers["cache-control"] == "no-cache"  # An update must show at once.
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/projects", headers={"Origin": address}).json() == []
        # Other websites, and the developers' address, are strangers here.
        for origin in ("https://example.com", "http://127.0.0.1:5173"):
            assert client.get("/api/projects", headers={"Origin": origin}).status_code == 403
        assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
        assert client.get("/../data/loxic.log").status_code == 404


def test_documents_can_be_read_while_the_window_is_open(window, tmp_path):
    """The readers are programs of their own, and once hung on the pipe to the window."""
    _, address = window
    folder = tmp_path / "skripsi"
    folder.mkdir()
    (folder / "data.csv").write_text("suhu,ph\n27,7.1", encoding="utf-8")
    with httpx.Client(base_url=f"{address}/api", timeout=20, trust_env=False) as client:
        project = client.post("/projects", json={"name": "Air", "doc_type": "skripsi"}).json()["id"]
        made = client.post(f"/projects/{project}/folders", json={"path": str(folder)}).json()
        address = f"/projects/{project}/folders/{made['folders'][0]['id']}/document"
        assert "7.1" in client.get(address, params={"path": "data.csv"}).text


def test_the_backend_ends_when_the_window_is_gone(window):
    program, _ = window
    program.stdin.close()
    program.wait(timeout=10)


# Downloading models


class Ollama:
    def __init__(self, models, lines=()):
        self.models, self.lines, self.pulled = list(models), list(lines), []

    def __call__(self, request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": name} for name in self.models]})
        model = json.loads(request.content)["model"]
        self.pulled.append(model)
        if not any("error" in line for line in self.lines):
            self.models.append(model)
        return httpx.Response(200, text="\n".join(map(json.dumps, self.lines)))


@pytest.fixture
def ollama(monkeypatch):
    def install(*args):
        made = Ollama(*args)
        monkeypatch.setattr(ai, "_client", lambda timeout: httpx.Client(base_url=ai.OLLAMA, transport=httpx.MockTransport(made)))
        monkeypatch.setattr(downloads, "_now", downloads.Download())
        return made

    return install


def finished(client):
    for _ in range(100):
        if not (now := client.get("/api/ai").json())["download"]["running"]:
            return now
        time.sleep(0.05)
    raise AssertionError("still downloading")


PARTS = [
    {"status": "pulling manifest"},
    {"status": "pulling a", "digest": "a", "total": 100, "completed": 60},
    {"status": "pulling b", "digest": "b", "total": 50},
    {"status": "pulling a", "digest": "a", "total": 100, "completed": 100},
    {"status": "success"},
]


def test_missing_models_are_downloaded(client, ollama):
    fake = ollama([ai.SEARCH_MODEL], PARTS)
    before = client.get("/api/ai").json()
    assert (before["local"], before["missing"]) == ("no_model", [ai.CHAT_MODEL])
    assert client.post("/api/ai/download").status_code == 202
    after = finished(client)
    assert fake.pulled == [ai.CHAT_MODEL]  # What is there is not downloaded again.
    assert (after["local"], after["missing"], after["download"]["error"]) == ("ready", [], None)
    assert (after["download"]["done"], after["download"]["total"]) == (100, 150)


def test_a_failed_download_is_explained(client, ollama):
    ollama([], [{"error": "no space left on device"}])
    client.post("/api/ai/download")
    after = finished(client)
    assert after["local"] == "no_model"
    assert "coba lagi" in after["download"]["error"]


def test_nothing_is_downloaded_without_ollama(client, monkeypatch):
    monkeypatch.setattr(ai, "installed", lambda: None)
    assert client.get("/api/ai").json()["local"] == "no_ollama"
    answer = client.post("/api/ai/download")
    assert answer.status_code == 503 and "Ollama" in answer.json()["detail"]
