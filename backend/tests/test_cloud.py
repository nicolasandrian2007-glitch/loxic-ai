import json
import threading

import httpx
import pytest

from app import ai, catalogs, cloud, vault
from app.db import connect

KEY = "gsk_test_0123456789abcdWXYZ"
FORM = {
    "type": "object",
    "properties": {
        "words": {"type": "array", "items": {"type": "string", "maxLength": 5}, "minItems": 1, "maxItems": 2},
        "level": {"type": "integer", "enum": [1, 2]},
    },
    "required": ["words", "level"],
}
GOOD = {"words": ["abc"], "level": 1}


def answer(content=GOOD, **usage):
    text = content if isinstance(content, str) else json.dumps(content)
    usage = {"prompt_tokens": 1000, "completion_tokens": 100, **usage}
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}], "usage": usage})


class Internet:
    """Every request the app sends, and what comes back."""

    def __init__(self):
        self.sent: list[httpx.Request] = []
        self.answers: list = []
        self.models = [{"id": "openai/gpt-oss-120b"}, {"id": "whisper-large-v3"}, {"id": "qwen/qwen3.8-27b"}]
        self.key_status = 200

    def __call__(self, request):
        if request.method == "GET":
            return httpx.Response(self.key_status, json={"data": self.models})
        self.sent.append(request)
        found = self.answers.pop(0) if self.answers else answer()
        if isinstance(found, Exception):
            raise found
        return found

    @property
    def bodies(self):
        return [json.loads(request.content) for request in self.sent]


@pytest.fixture
def internet(monkeypatch):
    net = Internet()
    real = cloud._client

    def client(timeout):
        made = real(timeout)
        assert made.follow_redirects is False
        return httpx.Client(transport=httpx.MockTransport(net), follow_redirects=made.follow_redirects)

    monkeypatch.setattr(cloud, "_client", client)
    return net


@pytest.fixture
def local(monkeypatch):
    asked = []
    monkeypatch.setattr(ai, "status", lambda *_: "ready")
    monkeypatch.setattr(ai, "_ask_local", lambda instructions, *_: asked.append(instructions) or {"by": "local"})
    return asked


@pytest.fixture
def project(client, internet, local):
    """A project that may use Groq."""
    project_id = client.post("/api/projects", json={"name": "A", "doc_type": "skripsi"}).json()["id"]
    assert client.put("/api/ai/keys/groq", json={"key": f" {KEY}\n"}).status_code == 204
    assert allow(client, project_id).status_code == 204
    return project_id


def allow(client, project_id, model="openai/gpt-oss-120b", agreed=True, service="groq"):
    return client.put(f"/api/projects/{project_id}/ai", json={"service": service, "model": model, "agreed": agreed})


class Stop:
    """Stands in for the stop signal of a job, so that no test has to wait."""

    def __init__(self):
        self.waits = []

    def wait(self, seconds):
        self.waits.append(seconds)
        return False


def ask(project_id, **more):
    """One question as a background job would ask it. Gives the answer and the notes."""
    notes = []
    found = []

    def work():
        ai.begin(project_id, Stop(), notes)
        for _ in range(more.pop("times", 1)):
            found.append(ai.ask_json("Do it", "secret text", FORM, **more))

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    return found[-1] if found else None, notes


def test_key_is_encrypted_and_never_shown(client, project):
    assert client.get("/api/ai").json()["keys"] == {"groq": "WXYZ"}
    everything = client.get("/api/ai").text + client.get(f"/api/projects/{project}/ai").text
    assert KEY not in everything
    with connect() as db:
        secret = db.execute("SELECT secret FROM api_keys").fetchone()["secret"]
    assert KEY.encode() not in secret
    assert vault.key_of("groq") == KEY


@pytest.mark.parametrize("key", ["", "short", "has space in the middle 123", "line\nbreak-0123456789abc", "kunci-é-0123456789abc"])
def test_odd_keys_are_refused(client, internet, key):
    assert client.put("/api/ai/keys/groq", json={"key": key}).status_code == 422
    assert client.get("/api/ai").json()["keys"] == {}


@pytest.mark.parametrize("status", [400, 401, 403])
def test_key_the_service_refuses_is_not_saved(client, internet, status):
    internet.key_status = status
    refused = client.put("/api/ai/keys/gemini", json={"key": KEY})
    assert refused.status_code == 422 and "menolak" in refused.json()["detail"]
    assert client.get("/api/ai").json()["keys"] == {}


def test_nothing_is_sent_unless_the_project_allows_it(client, internet, local, project):
    other = client.post("/api/projects", json={"name": "B", "doc_type": "makalah"}).json()["id"]
    assert client.get(f"/api/projects/{other}/ai").json() == {"cloud": None, "keys": ["groq"]}
    assert ask(other) == ({"by": "local"}, [])
    assert ai.ask_json("No project", "x", FORM) == {"by": "local"}
    assert internet.sent == []


def test_the_user_must_agree_first(client, internet, local, project):
    client.delete(f"/api/projects/{project}/ai")
    assert allow(client, project, agreed=False).status_code == 422
    assert allow(client, project, model="whisper-large-v3").status_code == 422
    assert ask(project)[0] == {"by": "local"}
    assert internet.sent == []
    assert allow(client, 999).status_code == 404


def test_question_goes_to_the_chosen_model_only(client, internet, local, project):
    found, notes = ask(project, times=2)
    assert found == GOOD and local == []
    assert notes == ["Dibantu Groq, model openai/gpt-oss-120b"]
    request = internet.sent[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = internet.bodies[0]
    assert body["model"] == "openai/gpt-oss-120b" and body["reasoning_effort"] == "low"
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["additionalProperties"] is False and "maxItems" not in schema["properties"]["words"]
    [used] = client.get("/api/ai").json()["usage"]
    assert (used["requests"], used["today"], used["tokens_in"], used["tokens_out"]) == (2, 2, 2000, 200)
    assert used["cost"] == pytest.approx(2 * (1000 * 0.33 + 100 * 0.71) / 1_000_000)


def test_turning_it_off_works_at_once(client, internet, local, project):
    ai.begin(project, threading.Event(), [])
    assert ai.ask_json("a", "b", FORM) == GOOD
    client.delete(f"/api/projects/{project}/ai")
    assert ai.ask_json("a", "b", FORM) == {"by": "local"}
    ai._work.set(None)


def test_many_small_questions_stay_here(client, internet, local, project, monkeypatch):
    assert ask(project, small=True)[0] == {"by": "local"} and internet.sent == []
    monkeypatch.setattr(ai, "status", lambda *_: "no_model")
    assert ask(project, small=True)[0] == GOOD


def test_answer_is_cut_to_size_and_checked(internet, local, project):
    internet.answers = [answer({"words": ["abcdefgh", "b", "c"], "level": 2, "extra": 1})]
    assert ask(project)[0] == {"words": ["abcde", "b"], "level": 2}
    for wrong in ({"words": [], "level": 1}, {"words": ["a"], "level": 3}, {"level": 1}, "not json", "[1]"):
        internet.answers = [answer(wrong)]
        found, notes = ask(project)
        assert found == {"by": "local"} and "tidak lengkap" in notes[0]


@pytest.mark.parametrize(
    ("failure", "word", "lasting"),
    [
        (httpx.Response(401), "ditolak", True),
        (httpx.Response(402), "saldonya", True),
        (httpx.Response(413), "terlalu panjang", False),
        (httpx.Response(429, headers={"retry-after": "4000"}), "kuotanya", True),
        (httpx.Response(302, headers={"location": "https://evil.example/"}), "terganggu", True),
        (httpx.ConnectError("x"), "internet", True),
        (httpx.ReadTimeout("x"), "merespons", True),
    ],
)
def test_local_ai_takes_over(internet, local, project, failure, word, lasting):
    internet.answers = [failure, failure] if getattr(failure, "status_code", 0) == 302 else [failure]
    before = len(internet.answers)
    found, notes = ask(project, times=2)
    assert word in notes[0] and "AI lokal" in notes[0] and KEY not in notes[0]
    # After a lasting problem the rest of the job does not try again.
    assert (found == {"by": "local"}) is lasting
    assert len(internet.sent) == before + (not lasting)


def test_a_limit_per_minute_is_waited_for(internet, local, project):
    stop = Stop()
    ai.begin(project, stop, [])
    internet.answers = [httpx.Response(429, headers={"retry-after": "7"})]
    assert ai.ask_json("a", "b", FORM) == GOOD
    assert stop.waits == [7.0]
    ai._work.set(None)


def test_model_that_refuses_the_exact_form_is_asked_in_words(internet, local, project):
    internet.answers = [httpx.Response(400), answer("```json\n" + json.dumps(GOOD) + "\n```")]
    assert ask(project)[0] == GOOD
    assert internet.bodies[1]["response_format"] == {"type": "json_object"}
    assert "JSON schema" in internet.bodies[1]["messages"][0]["content"]


def test_clear_error_when_neither_works(client, internet, local, project, monkeypatch):
    monkeypatch.setattr(ai, "status", lambda *_: "no_ollama")
    ai.begin(project, threading.Event(), [])
    internet.answers = [httpx.Response(401)]
    with pytest.raises(ai.AppError, match="AI lokal juga belum siap"):
        ai.ask_json("a", "b", FORM)
    ai._work.set(None)


def test_a_new_key_does_not_turn_projects_on_again(client, internet, local, project):
    client.delete("/api/ai/keys/groq")
    client.put("/api/ai/keys/groq", json={"key": KEY})
    assert client.get(f"/api/projects/{project}/ai").json()["cloud"] is None
    assert ask(project)[0] == {"by": "local"} and internet.sent == []


def test_openrouter_only_uses_companies_that_do_not_keep_the_text(client, internet, local, project):
    price = {"prompt": "0.0000001", "completion": "0.0000005"}
    can = ["structured_outputs", "reasoning"]
    internet.models = [
        {"id": "a/paid", "name": "Paid", "pricing": price, "supported_parameters": can},
        {"id": "a/paid:batch", "pricing": price, "supported_parameters": can},
        {"id": "~a/latest", "pricing": price, "supported_parameters": can},
        {"id": "a/simple:free", "pricing": price, "supported_parameters": []},
        {"id": "a/free:free", "name": "Free", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": can},
    ]
    client.put("/api/ai/keys/openrouter", json={"key": KEY})
    listed = client.get("/api/ai/services/openrouter/models").json()
    assert [(m["id"], m["free"], m["price_in"]) for m in listed] == [("a/free:free", True, 0.0), ("a/paid", False, 0.1)]
    assert allow(client, project, "a/paid", service="openrouter").status_code == 204
    internet.answers = [answer(cost=0.002)]
    ask(project)
    assert internet.bodies[0]["provider"] == {"data_collection": "deny", "require_parameters": True}
    assert client.get("/api/ai").json()["usage"][0]["cost"] == 0.002


def test_status_of_a_project_with_cloud(client, internet, local, project, monkeypatch):
    other = client.post("/api/projects", json={"name": "B", "doc_type": "makalah"}).json()["id"]
    monkeypatch.setattr(ai, "status", lambda *_: "no_model")
    assert client.get(f"/api/projects/{project}/chat").json()["ai"] == "ready"
    assert client.get(f"/api/projects/{other}/chat").json()["ai"] == "no_model"


def test_openalex_key_goes_to_openalex_only(client, monkeypatch):
    sent = []

    def get(url, headers=None, **_):
        sent.append((url, (headers or {}).get("Authorization")))
        return httpx.Response(200, json={"results": [], "message": {"items": []}}, request=httpx.Request("GET", url))

    monkeypatch.setattr(catalogs.httpx, "get", get)
    monkeypatch.setattr(catalogs, "_PAUSE", dict.fromkeys(catalogs.NAMES, 0))
    assert client.put("/api/ai/keys/openalex", json={"key": KEY}).status_code == 204
    for name in ("openalex", "crossref", "doaj"):
        catalogs.search(name, "air")
    assert [key for url, key in sent if "openalex" in url] == [f"Bearer {KEY}"] * 2
    assert all(key is None and KEY not in url for url, key in sent if "openalex" not in url)
