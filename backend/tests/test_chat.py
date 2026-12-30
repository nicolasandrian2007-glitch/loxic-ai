import json
import threading
import time

import pytest

from app import ai, claims, index, manager
from app.db import connect

from .test_search import fake_ai, project, read_all  # noqa: F401 (fixtures)

OXYGEN = "Oksigen terlarut turun saat suhu naik"


@pytest.fixture
def model(monkeypatch, fake_ai):  # noqa: F811
    """A stand-in chat model: `plan` and `answer` are what it will say; `asked` what it saw."""

    class Model:
        plan = {"action": "answer", "queries": ["oksigen terlarut suhu"], "files": []}
        answer = {"found": True, "statements": [{"source": 1, "quote": OXYGEN, "text": "Suhu menurunkan oksigen."}]}
        review = {"verdict": "supported"}
        recheck = {"verdict": "supported", "claim_parts": [{"proven": True}]}
        asked: list[dict] = []

    fake = Model()
    fake.asked = []

    def ask_json(instructions, question, *_, **__):
        if instructions == claims.REVIEW_INSTRUCTIONS:
            return fake.review
        if instructions == claims.RECHECK_INSTRUCTIONS:
            return fake.recheck
        fake.asked.append(json.loads(question))
        return fake.plan if instructions == manager.PLAN_INSTRUCTIONS else fake.answer

    monkeypatch.setattr(ai, "ask_json", ask_json)
    monkeypatch.setattr(ai, "chat_is_loaded", lambda: True)
    return fake


def wait(client, project):  # noqa: F811
    for _ in range(200):
        chat = client.get(f"/api/projects/{project['id']}/chat").json()
        if not chat["running"]:
            return chat
        time.sleep(0.03)
    raise AssertionError("no answer")


def ask(client, project, text="Apa pengaruh oksigen terlarut suhu?"):  # noqa: F811
    response = client.post(f"/api/projects/{project['id']}/chat", json={"text": text})
    assert response.status_code == 202, response.text
    chat = wait(client, project)
    assert chat["error"] is None
    return chat["messages"][-1]


def test_an_answer_cites_file_and_page(client, project, model):  # noqa: F811
    read_all(client, project)
    answer = ask(client, project)
    assert answer["kind"] == "answer"
    assert [(s["text"], s["source"], s["problem"]) for s in answer["statements"]] == [("Suhu menurunkan oksigen.", 1, None)]
    source = answer["sources"][0]
    assert (source["number"], source["path"], source["page"], source["available"]) == (1, "jurnal/air.pdf", 2, True)
    # What the screen sends to open the source.
    opened = client.get(
        f"/api/projects/{project['id']}/folders/{source['folder_id']}/document",
        params={key: source[key] for key in ("path", "start", "sheet")},
    )
    assert opened.status_code == 200 and OXYGEN in opened.text
    messages = client.get(f"/api/projects/{project['id']}/chat").json()["messages"]
    assert [message["role"] for message in messages] == ["user", "assistant"]


def test_nothing_found_is_said_and_the_model_is_not_asked_to_write(client, project, model):  # noqa: F811
    read_all(client, project)
    model.plan = {**model.plan, "queries": ["resep rendang"]}
    assert ask(client, project, "rendang padang")["kind"] == "not_found"
    assert len(model.asked) == 1  # Only the plan.
    model.plan = {**model.plan, "queries": ["oksigen terlarut suhu"]}
    model.answer = {"found": False, "statements": []}
    assert ask(client, project)["text"] == manager.NOT_FOUND


def test_a_claim_its_source_does_not_support_is_marked(client, project, model):  # noqa: F811
    read_all(client, project)
    model.review = {"verdict": "not_in_source"}
    assert ask(client, project)["statements"][0]["problem"] is None  # Cleared by the second look.
    model.recheck = {"verdict": "supported", "claim_parts": [{"proven": True}, {"proven": False}]}
    answer = ask(client, project)
    assert (answer["statements"][0]["problem"], answer["text"]) == ("support", manager.UNSURE)


@pytest.mark.parametrize(
    "question, language",
    [
        ("What are the limitations?", "English"),
        ("Apa itu Internet of Things?", "Indonesian"),
        ("Ringkas jurnal.docx", "Indonesian"),
    ],
)
def test_answers_follow_the_language_of_the_question(question, language):
    assert manager._language(question) == language


SOURCES = [
    {"path": "a.pdf", "text": "Galat sensor pH sebesar 2,1 persen.\nData terkirim 98 persen."},
    {"path": "b.pdf", "text": "Baterai bertahan 74 hari."},
]


@pytest.mark.parametrize(
    "source, quote, text, expected",
    [
        (1, "galat sensor pH sebesar 2,1 persen", "Galatnya 2.1%.", (1, None)),
        (1, "sebesar 2,1 persen. Data terkirim", "Data terkirim.", (1, None)),
        (1, "Galat sensor pH ... 98 persen", "Baik.", (1, None)),
        (1, "Baterai bertahan 74 hari", "Tahan 74 hari.", (2, None)),  # Wrong number, corrected.
        (1, "Galat sensor pH sebesar 5 persen", "Galatnya 5 persen.", (1, "quote")),
        (1, "Galat sensor pH", "Galatnya 3,1 persen.", (1, "number")),
        (1, "Galat sensor", "Galatnya kecil.", (1, "quote")),
        (2, "", "Tahan lama.", (2, "quote")),
        (2, "...", "Tahan lama.", (2, "quote")),
    ],
)
def test_quotes_and_numbers_are_checked(source, quote, text, expected):
    checked = manager.check_statement({"source": source, "quote": quote, "text": text}, SOURCES)
    assert (checked["source"], checked["problem"]) == expected


@pytest.mark.parametrize("action, text", [("help", manager.HELP), ("tidy", manager.TIDY), ("write", manager.WRITE)])
def test_other_requests_get_fixed_text(client, project, model, action, text):  # noqa: F811
    model.plan = {"action": action, "queries": ["x"], "files": []}
    answer = ask(client, project, "halo")
    assert (answer["kind"], answer["text"], answer["sources"]) == ("text", text, [])
    assert len(model.asked) == 1


def test_file_list_comes_from_the_index(client, project, model):  # noqa: F811
    model.plan = {"action": "list_files", "queries": ["x"], "files": []}
    assert "Belum ada dokumen" in ask(client, project)["text"]
    read_all(client, project)
    assert ask(client, project)["text"].splitlines()[1:] == ["bab2.docx", "data.csv", "jurnal/air.pdf"]


def test_summary_reads_only_the_named_file(client, project, model):  # noqa: F811
    read_all(client, project)
    model.plan = {"action": "summary", "queries": ["ringkasan"], "files": ["tidak-ada.pdf"]}
    assert ask(client, project, "ringkas itu")["text"] == manager.WHICH_FILE
    ask(client, project, "Ringkas AIR.pdf")
    assert [source["file"] for source in model.asked[-1]["sources"]] == ["jurnal/air.pdf"] * 2
    model.plan["files"] = ["data.csv"]
    model.answer = {"found": True, "statements": [{"source": 1, "quote": "Hulu 12", "text": "Data hulu."}]}
    answer = ask(client, project, "ringkas itu")
    assert "beberapa bagian" not in answer["text"] or len(model.asked[-1]["sources"]) == manager.PASSAGES
    assert {source["path"] for source in answer["sources"]} == {"data.csv"}


def test_a_wrong_guess_by_the_model_does_not_hide_other_files(client, project, model):  # noqa: F811
    read_all(client, project)
    model.plan = {**model.plan, "files": ["data.csv"]}
    assert ask(client, project)["sources"][0]["path"] == "jurnal/air.pdf"
    # A file the user names does limit the search.
    ask(client, project, "oksigen terlarut suhu di data.csv")
    assert {source["file"] for source in model.asked[-1]["sources"]} == {"data.csv"}


def test_the_model_sees_the_conversation(client, project, model):  # noqa: F811
    read_all(client, project)
    ask(client, project, "Pertanyaan pertama")
    ask(client, project, "Kalau yang itu?")
    plan = model.asked[-2]
    assert [turn["text"] for turn in plan["conversation"]] == ["Pertanyaan pertama", "Suhu menurunkan oksigen."]
    # The follow-up means nothing to the search on its own.
    assert model.asked[-1]["search_queries"] == ["oksigen terlarut suhu"]


def test_withdrawn_folders_are_no_longer_used(client, project, model):  # noqa: F811
    read_all(client, project)
    ask(client, project, "Pertanyaan pertama")
    folder = project["folders"][0]["id"]
    assert client.delete(f"/api/projects/{project['id']}/folders/{folder}").status_code == 204
    old = client.get(f"/api/projects/{project['id']}/chat").json()["messages"][-1]
    assert old["sources"][0]["available"] is False
    assert ask(client, project)["kind"] == "not_found"
    assert "Suhu menurunkan oksigen." not in json.dumps(model.asked[-1])


def test_access_withdrawn_while_answering(client, project, model, monkeypatch):  # noqa: F811
    read_all(client, project)
    folder = project["folders"][0]["id"]
    real = manager._write

    def write(*arguments):
        index.forget_folder(project["id"], folder)
        return real(*arguments)

    monkeypatch.setattr(manager, "_write", write)
    answer = ask(client, project)
    assert (answer["kind"], answer["statements"]) == ("error", [])


def test_citations_follow_moved_files(client, project, model):  # noqa: F811
    read_all(client, project)
    ask(client, project)
    index.rename_file(project["id"], project["folders"][0]["id"], "jurnal/air.pdf", "Teori/air.pdf")
    messages = client.get(f"/api/projects/{project['id']}/chat").json()["messages"]
    assert messages[-1]["sources"][0]["path"] == "Teori/air.pdf"


def test_stop_busy_and_clear(client, project, model, monkeypatch):  # noqa: F811
    read_all(client, project)
    url = f"/api/projects/{project['id']}/chat"
    entered, release = threading.Event(), threading.Event()

    def slow(*_, **__):
        entered.set()
        release.wait(5)
        return model.plan

    monkeypatch.setattr(ai, "ask_json", slow)
    assert client.post(url, json={"text": "satu"}).status_code == 202
    assert entered.wait(5)
    assert client.get(url).json()["step"] == "Memahami pertanyaan"
    assert client.post(url, json={"text": "dua"}).status_code == 409
    assert client.delete(url).status_code == 409
    assert client.delete(f"{url}/current").status_code == 202
    release.set()
    messages = wait(client, project)["messages"]
    assert [(m["kind"], m["text"]) for m in messages] == [("text", "satu"), ("error", "Dihentikan sebelum selesai.")]
    assert client.delete(url).status_code == 204
    assert client.get(url).json()["messages"] == []


def test_ai_failure_is_shown_and_deleted_projects_stay_deleted(client, project, model, monkeypatch):  # noqa: F811
    def broken(*_, **__):
        raise ai.AppError(503, "AI lokal gagal merespons.")

    monkeypatch.setattr(ai, "ask_json", broken)
    answer = ask(client, project)
    assert (answer["kind"], answer["text"]) == ("error", "AI lokal gagal merespons.")
    client.delete(f"/api/projects/{project['id']}")
    manager.reply(project["id"], 1, "halo", manager.Job())
    with connect() as db:
        assert db.execute("SELECT count(*) FROM chat_messages").fetchone()[0] == 0
    assert client.get(f"/api/projects/{project['id']}/chat").status_code == 404
    assert client.post(f"/api/projects/{project['id']}/chat", json={"text": "halo"}).status_code == 404


def test_opening_the_chat_loads_the_model_once(client, project, model, monkeypatch):  # noqa: F811
    loads = []
    monkeypatch.setattr(ai, "load_chat", lambda: loads.append(1))
    url = f"/api/projects/{project['id']}/chat/prepare"
    assert client.post(url).status_code == 202 and loads == []  # Already loaded.
    monkeypatch.setattr(ai, "chat_is_loaded", lambda: False)
    assert client.post(url).status_code == 202 and loads == [1]
    monkeypatch.setattr(ai, "status", lambda *_: "no_ollama")
    assert client.post(url).status_code == 202 and loads == [1]


def test_the_check_reads_the_text_around_the_quote():
    text = "awal " * 200 + "Baterai bertahan\n74 hari. " + "akhir " * 200
    near = claims._around(text, "Baterai bertahan 74 hari.")
    assert "Baterai bertahan 74 hari." in near and len(near) < 450
    assert claims._around("a b", "") == claims._around("a b", "tidak ada") == "a b"
