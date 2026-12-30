import json
import threading
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from app import jobs, manager, office, template_agent, writing_agent
from app.db import connect

from .test_search import fake_ai, project, read_all  # noqa: F401 (fixtures)
from .test_writing import approve, model, paper, set_mode  # noqa: F401 (fixture)

ORIGIN = {"origin": "http://127.0.0.1:5173"}
SECTIONS = template_agent.library()["skripsi"]["sections"]


@pytest.fixture
def agents(client, project, model, monkeypatch):  # noqa: F811
    """The office of a project; `plan` is what the Manager makes of an instruction."""

    class Agents:
        url = f"/api/projects/{project['id']}/office"
        id = project["id"]
        plan = {"action": "write", "queries": ["x"], "files": []}

        def ask(self, text, **more):
            answer = client.post(self.url, json={"text": text, **more})
            assert answer.status_code == 202, answer.text
            for _ in range(400):
                shown = client.get(self.url).json()
                if shown["running"] is None:
                    return shown
                time.sleep(0.03)
            raise AssertionError("did not finish")

    made = Agents()
    monkeypatch.setattr(manager, "make_plan", lambda *_: made.plan)
    return made


def test_one_instruction_goes_through_the_agents(client, project, agents):  # noqa: F811
    shown = agents.ask("Susun draf Bab 2 Tinjauan Pustaka")
    task = shown["history"][0]
    assert (task["state"], task["tab"], task["title"]) == ("done", "tulis", "Susun draf Bab 2 Tinjauan Pustaka")
    order = list(dict.fromkeys(step["agent"] for step in task["steps"]))
    assert order == ["manager", "template", "file_manager", "writing", "research"]
    texts = [step["text"] for step in task["steps"]]
    assert "Membaca jurnal/air.pdf" in texts and "Menulis Penelitian Terdahulu" in texts
    assert "Template Skripsi dipilih" in task["note"] and "belum terbukti" in task["note"]
    drafts = client.get(f"/api/projects/{project['id']}/writing").json()["drafts"]
    assert drafts[0]["title"] == "Tinjauan Pustaka"


def test_an_existing_draft_is_never_replaced_from_the_office(client, project, agents):  # noqa: F811
    agents.ask("Susun draf Bab 2")
    before = client.get(f"/api/projects/{project['id']}/writing").json()["drafts"]
    task = agents.ask("Susun draf Bab 2")["history"][0]
    assert task["state"] == "failed" and "sudah punya draf" in task["note"]
    assert client.get(f"/api/projects/{project['id']}/writing").json()["drafts"] == before


def test_it_pauses_until_the_user_approved_papers(client, project, agents, monkeypatch):  # noqa: F811
    from app import research_agent

    record = paper()
    monkeypatch.setattr(research_agent, "find", lambda *_: {"queries": ["q"], "problems": [], "records": [record]})
    set_mode(client, project, "gabungan")
    shown = agents.ask("Susun draf Bab 2")
    assert (shown["history"][0]["state"], shown["history"][0]["tab"]) == ("paused", "sumber")
    assert [(w["agent"], w["tab"]) for w in shown["waiting"]] == [("research", "sumber")]
    assert next(a for a in shown["agents"] if a["key"] == "research")["state"] == "waiting"
    drafts = f"/api/projects/{project['id']}/writing"
    assert client.get(drafts).json()["drafts"] == []  # Nothing is written before that.
    source = client.get(f"/api/projects/{project['id']}/research").json()["found"][0]
    client.post(f"/api/projects/{project['id']}/research/sources/{source['id']}/decision", json={"state": "approved"})
    assert agents.ask("Susun draf Bab 2", search=False)["history"][0]["state"] == "done"
    assert client.get(drafts).json()["drafts"]


def test_local_projects_never_search_online(client, agents, monkeypatch):
    from app import catalogs

    monkeypatch.setattr(catalogs, "search", lambda *_: pytest.fail("went online"))
    assert agents.ask("Susun draf Bab 2")["history"][0]["state"] == "done"
    agents.plan = {**agents.plan, "action": "research"}
    task = agents.ask("Carikan jurnal tentang sensor pH")["history"][0]
    assert task["state"] == "failed" and "hanya memakai dokumen lokal" in task["note"]


def test_questions_are_answered_in_the_chat(client, project, agents):  # noqa: F811
    agents.plan = {**agents.plan, "action": "help"}
    task = agents.ask("Halo, bisa apa?")["history"][0]
    assert (task["state"], task["tab"]) == ("done", "tanya")
    messages = client.get(f"/api/projects/{project['id']}/chat").json()["messages"]
    assert [m["text"] for m in messages] == ["Halo, bisa apa?", manager.HELP]


def test_tidying_only_proposes(client, project, agents, research, monkeypatch):  # noqa: F811
    from app import file_manager

    answer = {"category": "teori", "topic": "Air", "relevance": "relevan", "reason": "Tentang air."}
    monkeypatch.setattr(file_manager, "_classify", lambda *_: answer)
    agents.plan = {**agents.plan, "action": "tidy"}
    before = sorted(p.name for p in research.rglob("*"))
    shown = agents.ask("Rapikan file saya")
    assert shown["history"][0]["state"] == "done" and shown["waiting"][0]["tab"] == "dokumen"
    assert sorted(p.name for p in research.rglob("*")) == before


def test_work_started_in_a_tab_shows_up_too(client, project, agents):  # noqa: F811
    read_all(client, project)
    shown = client.get(agents.url).json()
    assert (shown["history"][0]["title"], shown["history"][0]["note"]) == ("Membaca dokumen", "3 dokumen baru atau berubah dibaca")
    worker = next(a for a in shown["agents"] if a["key"] == "file_manager")
    assert worker["state"] == "idle" and worker["text"].startswith("Membaca ")
    assert client.delete(f"{agents.url}/history").status_code == 204
    assert client.get(agents.url).json()["history"] == []


def test_the_office_is_sent_live(client, project, agents, monkeypatch):  # noqa: F811
    go = threading.Event()

    def slow(job):
        job.hand_to("template", "Langkah satu")
        go.wait(10)
        job.hand_to("writing", "Langkah dua")

    with client.websocket_connect(f"ws://127.0.0.1{agents.url}/live", headers=ORIGIN) as socket:
        assert socket.receive_json()["running"] is None
        jobs.start("office", project["id"], slow, "Tugas uji")
        seen = socket.receive_json()
        while not (seen["running"] and seen["running"]["steps"]):
            seen = socket.receive_json()
        assert {a["key"]: a["state"] for a in seen["agents"]}["template"] == "working"
        go.set()
        while seen["running"]:
            seen = socket.receive_json()
        assert [step["text"] for step in seen["history"][0]["steps"]] == ["Langkah satu", "Langkah dua"]


@pytest.mark.parametrize("headers", [{}, {"origin": "https://jahat.example"}])
def test_other_websites_cannot_listen_in(client, agents, headers):
    with pytest.raises(WebSocketDisconnect) as refused, client.websocket_connect(f"ws://127.0.0.1{agents.url}/live", headers=headers):
        pass
    assert refused.value.code == 1008  # Our own refusal, not one because of the host name.


def test_the_live_view_only_answers_on_this_computer(client, agents):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(f"ws://jahat.example{agents.url}/live", headers=ORIGIN):
        pass


def test_the_connection_ends_when_the_project_is_deleted(client, project, agents):  # noqa: F811
    with client.websocket_connect(f"ws://127.0.0.1{agents.url}/live", headers=ORIGIN) as socket:
        socket.receive_json()
        client.delete(f"/api/projects/{project['id']}")
        with pytest.raises(WebSocketDisconnect):
            while True:
                socket.receive_json()


def test_stopping_and_other_projects(client, project, agents):  # noqa: F811
    other = client.post("/api/projects", json={"name": "Lain", "doc_type": "makalah"}).json()["id"]
    jobs.start("office", project["id"], lambda job: job.stop.wait(10), "Lama")
    assert client.get(f"/api/projects/{other}/office").json()["elsewhere"] is True
    client.delete(f"/api/projects/{other}/office/job")  # Not its job, so nothing happens.
    assert client.get(agents.url).json()["running"]["stopping"] is False
    client.delete(f"{agents.url}/job")
    for _ in range(100):
        if (shown := client.get(agents.url).json())["running"] is None:
            break
        time.sleep(0.03)
    assert shown["history"][0]["state"] == "stopped"


def test_only_the_latest_tasks_are_kept(client, project):  # noqa: F811
    for number in range(jobs.TASKS_KEPT + 3):
        jobs._remember(project["id"], jobs.Job(title=str(number)))
    with connect() as db:
        assert db.execute("SELECT count(*), min(id) FROM agent_tasks").fetchone()[0] == jobs.TASKS_KEPT


@pytest.mark.parametrize(
    "text, title",
    [
        ("Susun draf Bab 2", "Tinjauan Pustaka"),
        ("tolong tulis bab II dong", "Tinjauan Pustaka"),
        ("Tuliskan latar belakang", "Pendahuluan"),
        ("Buatkan kajian pustaka tentang pH", "Tinjauan Pustaka"),
    ],
)
def test_the_chapter_is_recognised(text, title):
    assert office._chapter(text, SECTIONS)["title"] == title


@pytest.mark.parametrize("text, said", [("Tulis Bab 4", "data atau keputusan Anda"), ("Tulis sesuatu", "Bab mana")])
def test_other_chapters_are_refused_with_a_suggestion(text, said):
    with pytest.raises(office.AppError) as refused:
        office._chapter(text, SECTIONS)
    assert said in refused.value.message and "Bab 2 Tinjauan Pustaka" in refused.value.message


@pytest.mark.parametrize(
    "text, wish",
    [("Susun draf Bab 2", ""), ("Susun draf Bab 2, tekankan sensor pH", "tekankan sensor pH"), ("Tulis bab 2 yang membahas IoT", "yang membahas IoT")],
)
def test_extra_wishes_are_passed_on(text, wish):
    assert office._wish(text) == wish
