import re
import threading
import time
import zlib

import pytest

from app import ai, index
from app.chunks import SIZE, make_passages, split_text

from .samples import make_docx, make_pdf


def fake_vectors(texts):
    """Texts that share words get similar vectors. Real meaning needs the real model."""
    vectors = []
    for text in texts:
        vector = [0.01] * 256
        for word in re.findall(r"\w+", text.lower()):
            vector[zlib.crc32(word.encode()) % 256] += 1
        vectors.append(vector)
    return vectors


@pytest.fixture
def fake_ai(monkeypatch):
    monkeypatch.setattr(ai, "status", lambda *_: "ready")
    monkeypatch.setattr(ai, "embed_documents", fake_vectors)
    monkeypatch.setattr(ai, "embed_question", lambda question: fake_vectors([question])[0])


@pytest.fixture
def project(client, research, fake_ai):
    for file in (research / "jurnal" / "ph-air.pdf", research / "Catatan.docx"):
        file.unlink()
    make_pdf(research / "jurnal" / "air.pdf", ["Pendahuluan penelitian", "Oksigen terlarut turun saat suhu naik"])
    make_docx(research / "bab2.docx")
    (research / "data.csv").write_text("Lokasi;Kekeruhan\n" + "Hulu;12\n" * 400)
    created = client.post("/api/projects", json={"name": "Air", "doc_type": "skripsi"}).json()
    return client.post(f"/api/projects/{created['id']}/folders", json={"path": str(research)}).json()


def read_all(client, project):
    url = f"/api/projects/{project['id']}/index"
    assert client.post(url).status_code == 202
    for _ in range(200):
        status = client.get(url).json()
        if not status["running"]:
            return status
        time.sleep(0.05)
    raise AssertionError("indexing did not finish")


def search(client, project, question):
    answer = client.get(f"/api/projects/{project['id']}/search", params={"q": question})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_search_gives_the_place_to_cite(client, project):
    status = read_all(client, project)
    assert (status["files"], status["error"]) == (3, None)
    assert [note["path"] for note in status["notes"]] == ["data.csv"]

    best = search(client, project, "oksigen terlarut suhu")[0]
    assert (best["path"], best["page"], best["start"], best["changed"]) == ("jurnal/air.pdf", 2, 1, False)
    best = search(client, project, "tinjauan pustaka: air bersih penting Sari")[0]
    assert (best["path"], best["section"]) == ("bab2.docx", "BAB II Tinjauan Pustaka")
    best = search(client, project, "lokasi kekeruhan hulu")[0]
    assert best["path"] == "data.csv" and best["first_row"] is not None
    # Nothing related: say so, rather than show the least bad passage.
    assert search(client, project, "resep rendang padang") == []


def test_only_changed_files_are_read_again(client, project, research, monkeypatch):
    read_all(client, project)
    read = []
    original = index.read_whole_document
    monkeypatch.setattr(index, "read_whole_document", lambda path: read.append(path.name) or original(path))
    read_all(client, project)
    assert read == []

    make_pdf(research / "jurnal" / "air.pdf", ["Mikroplastik di muara sungai"])
    (research / "bab2.docx").unlink()
    assert search(client, project, "oksigen terlarut suhu")[0]["changed"] is True
    assert "bab2.docx" not in {result["path"] for result in search(client, project, "air bersih penting")}
    assert read_all(client, project)["files"] == 2
    assert read == ["air.pdf"]
    texts = [result["text"] for result in search(client, project, "mikroplastik muara")]
    assert "Mikroplastik di muara sungai" in texts and not any("Oksigen" in text for text in texts)


def test_revoked_folder_leaves_the_index(client, project):
    read_all(client, project)
    folder = project["folders"][0]["id"]
    assert client.delete(f"/api/projects/{project['id']}/folders/{folder}").status_code == 204
    assert search(client, project, "oksigen") == []
    assert index._passages(project["id"]).count() == 0


def test_folder_revoked_during_reading_is_not_stored(client, project, monkeypatch):
    reading, revoked = threading.Event(), threading.Event()

    def slow_vectors(texts):
        reading.set()
        assert revoked.wait(10)
        return fake_vectors(texts)

    monkeypatch.setattr(ai, "embed_documents", slow_vectors)
    url = f"/api/projects/{project['id']}"
    client.post(f"{url}/index")
    assert reading.wait(20)
    assert client.post(f"{url}/index").status_code == 409
    client.delete(f"{url}/folders/{project['folders'][0]['id']}")
    revoked.set()
    while client.get(f"{url}/index").json()["running"]:
        time.sleep(0.05)
    assert index._passages(project["id"]).count() == 0


def test_projects_do_not_share_results(client, project):
    read_all(client, project)
    other = client.post("/api/projects", json={"name": "Lain", "doc_type": "makalah"}).json()
    assert search(client, other, "oksigen") == []
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/projects/{project['id']}/search", params={"q": "oksigen"}).status_code == 404


def test_unreadable_files_are_reported_and_skipped(client, project, research):
    make_pdf(research / "scan.pdf", [""])
    (research / "rusak.pdf").write_bytes(b"x")
    notes = {note["path"]: note["note"] for note in read_all(client, project)["notes"]}
    assert "pindaian" in notes["scan.pdf"] and "tidak bisa dibaca" in notes["rusak.pdf"]


@pytest.mark.parametrize(("status", "message"), [("no_ollama", "Ollama"), ("no_model", "halaman Model AI")])
def test_missing_ai_is_explained(client, project, monkeypatch, status, message):
    monkeypatch.setattr(ai, "status", lambda *_: status)
    for answer in (
        client.post(f"/api/projects/{project['id']}/index"),
        client.get(f"/api/projects/{project['id']}/search", params={"q": "oksigen"}),
    ):
        assert answer.status_code == 503 and message in answer.json()["detail"]


def test_document_text_only_goes_to_this_computer():
    assert ai.OLLAMA == "http://127.0.0.1:11434"
    with ai._client(1) as client:
        assert client.trust_env is False


def test_split_text_loses_nothing():
    words = [f"kata{number}" for number in range(2000)]
    pieces = list(split_text(" ".join(words)))
    assert all(len(piece) <= SIZE for piece in pieces)
    assert {word for piece in pieces for word in piece.split()} == set(words)
    assert len(list(split_text("x" * 5000))) < 8


def test_table_passages_repeat_the_header():
    rows = [["Lokasi", "pH"], *([f"Titik {n}", "7,1"] for n in range(300))]
    part = {"kind": "csv", "sheets": [], "blocks": [{"type": "table", "rows": rows}]}
    passages = make_passages([part])
    assert len(passages) > 1 and all(p["text"].startswith("Lokasi | pH") for p in passages)
    second = passages[1]
    assert rows[second["place"]["first_row"] - 1][0] == second["text"].split("\n")[1].split(" | ")[0]


def test_keyword_search_finds_exact_terms(client, project):
    read_all(client, project)
    found = index.keyword_search(project["id"], "oksigen terlarut di mana")
    assert [(result["path"], result["page"]) for result in found] == [("jurnal/air.pdf", 2)]
    assert index.keyword_search(project["id"], "resep rendang") == []
    client.delete(f"/api/projects/{project['id']}/folders/{project['folders'][0]['id']}")
    assert index.keyword_search(project["id"], "oksigen terlarut") == []
