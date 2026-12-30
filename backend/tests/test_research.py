import json
import time

import httpx
import pytest

from app import ai, catalogs, research_agent
from app.jobs import Job

TITLE = "Sistem Pemantau Kualitas Air Kolam Berbasis IoT"


def crossref(doi="10.1234/a", title=TITLE, year=2023, **more):
    author = [{"family": "Santoso", "given": "Budi"}]
    return {
        "DOI": doi, "title": [title], "author": author, "issued": {"date-parts": [[year, 5]]},
        "type": "journal-article", "container-title": ["Jurnal Teknologi"], "page": "1-9", **more,
    }  # fmt: skip


def openalex(doi="10.1234/a", title=TITLE, year=2023, author="Budi Santoso", **more):
    return {
        "id": "https://openalex.org/W1", "doi": doi and f"https://doi.org/{doi}", "title": title,
        "publication_year": year, "type": "article", "authorships": [{"author": {"display_name": author}}],
        "primary_location": {"landing_page_url": "https://jurnal.example/1", "source": {"type": "journal"}}, **more,
    }  # fmt: skip


@pytest.fixture
def web(monkeypatch):
    """A stand-in internet. `asked` is every request; a list or dict set to None is offline."""

    class Web:
        crossref: list | None = []
        openalex: list | None = []
        doaj: list | None = []
        registry: dict | None = {}

    web = Web()
    web.asked = []

    def get(url, params=None, headers=None, **options):
        assert options["follow_redirects"] is False
        web.asked.append((url, params, headers))
        params = params or {}
        request = httpx.Request("GET", url)

        def answer(status, data=None, **headers):
            return httpx.Response(status, json=data, headers=headers, request=request)

        host = httpx.URL(url).host
        items = {
            "api.crossref.org": web.registry if "filter" in params else web.crossref,
            "api.openalex.org": web.openalex, "doaj.org": web.doaj, "doi.org": web.registry,
        }[host]  # fmt: skip
        if items is None:
            raise httpx.ConnectError("offline")
        if host == "doi.org":
            return answer(404)
        if "filter" in params:
            wanted = [part.removeprefix("doi:") for part in params["filter"].split(",")]
            items = [items[doi] for doi in wanted if doi in items]
        return answer(200, {"message": {"items": items}} if host == "api.crossref.org" else {"results": items})

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(catalogs, "_PAUSE", dict.fromkeys(catalogs.NAMES, 0))
    monkeypatch.setattr(ai, "status", lambda *_: "ready")
    monkeypatch.setattr(ai, "ask_json", lambda *_, **__: {"indonesian": "air kolam", "english": ["pond water", "pond"]})
    monkeypatch.setattr(ai, "embed_question", lambda _: [1.0, 0.0])
    monkeypatch.setattr(ai, "embed_documents", lambda texts: [[0.1, 1.0] if "Rendang" in t else [1.0, 0.1] for t in texts])
    return web


@pytest.fixture
def base(client):
    project = client.post("/api/projects", json={"name": "Air", "doc_type": "skripsi"}).json()
    return f"/api/projects/{project['id']}/research"


def online(client, base, **rules):
    settings = {"mode": "gabungan", "rules": {"year_from": 2016, **rules}}
    assert client.put(f"{base}/settings", json=settings).status_code == 200


def finish(client, base):
    for _ in range(200):
        state = client.get(base).json()
        if not state["running"]:
            return state
        time.sleep(0.02)
    raise AssertionError("still running")


def search(client, base):
    response = client.post(f"{base}/search", json={"topic": "pemantau air kolam"})
    assert response.status_code == 202, response.text
    state = finish(client, base)
    assert state["error"] is None
    return state


def check(client, base, text):
    assert client.post(f"{base}/check", json={"text": text}).status_code == 202
    return finish(client, base)


def test_nothing_goes_online_until_the_user_allows_it(client, base, web):
    assert client.get(base).json()["settings"]["mode"] == "lokal"
    assert client.post(f"{base}/search", json={"topic": "air kolam"}).status_code == 409
    assert client.post(f"{base}/check", json={"text": "10.1038/nature14539"}).status_code == 409
    assert web.asked == []


def test_only_search_words_are_sent(client, base, web):
    online(client, base)
    web.openalex = [openalex()]
    web.registry = {"10.1234/a": crossref()}
    state = search(client, base)
    assert state["run"]["queries"] == ["air kolam", "pond water", "pond"]
    sent = [p.get("query.bibliographic") or p.get("search") or p.get("filter") for _, p, _ in web.asked if p]
    assert {text for text in sent if text} == {"air kolam", "pond water", "pond", "doi:10.1234/a"}
    assert "Air" not in json.dumps([[u, p, h] for u, p, h in web.asked])  # The project's name.
    assert not any("mailto" in str(request) or "@" in str(request) for request in web.asked)


def test_the_same_paper_is_shown_once_with_registry_details(client, base, web):
    online(client, base)
    web.crossref = [crossref(volume="7")]
    web.openalex = [openalex(abstract_inverted_index={"Isi": [0], "ringkas": [1]}), openalex(title="Resep Rendang", doi="10.1234/b")]
    web.doaj = [{"bibjson": {"title": TITLE, "year": "2023", "author": [{"name": "Budi Santoso"}], "identifier": []}}]
    [paper] = search(client, base)["found"]  # The recipe is about something else.
    assert (paper["doi"], paper["check"], paper["authors"]) == ("10.1234/a", "verified", ["Santoso, Budi"])
    assert paper["found_in"] == ["crossref", "openalex", "doaj"]
    assert paper["abstract"] == "Isi ringkas"
    assert paper["issues"] == []


@pytest.mark.parametrize(
    "registry, result",
    [
        ({"10.1234/a": crossref()}, "verified"),
        ({"10.1234/a": crossref(title=TITLE + ": Studi Kasus di Sleman")}, "verified"),
        ({"10.1234/a": crossref(title="Pond Monitoring System")}, "other_details"),
        ({"10.1234/a": crossref(year=2010)}, "other_details"),
        ({"10.1234/a": crossref(title="Deep learning", author=[{"family": "LeCun"}])}, "mismatch"),
        ({}, "unregistered"),
        (None, "unchecked"),
    ],
)
def test_a_doi_is_compared_with_the_registry(web, registry, result):
    web.registry = registry
    papers = research_agent.merge([[catalogs.from_openalex(openalex())]])
    research_agent.verify(papers)
    assert papers[0]["check"] == result


def test_a_catalogue_that_disagrees_with_crossref_is_noticed():
    listed = catalogs.from_openalex(openalex(title="Sesuatu yang sama sekali lain", author="Orang Lain"))
    papers = research_agent.merge([[catalogs.from_crossref(crossref())], [listed]])
    research_agent.verify(papers)
    assert [paper["check"] for paper in papers] == ["mismatch"]


def test_approving_outside_the_rules_needs_an_explicit_yes(client, base, web):
    online(client, base)
    web.crossref = [crossref(), crossref("10.1234/old", "Kualitas Air Kolam di Masa Lalu", 1999)]
    good, old = search(client, base)["found"]
    decide = lambda source, **body: client.post(f"{base}/sources/{source['id']}/decision", json=body)  # noqa: E731
    assert decide(good, state="approved").status_code == 200
    assert old["issues"] == ["terbit 1999, sebelum 2016"]
    refused = decide(old, state="approved")
    assert refused.status_code == 409 and "1999" in refused.json()["detail"]
    # Accepting one objection does not cover another.
    assert decide(old, state="approved", accepted=["tidak punya DOI"]).status_code == 409
    assert decide(old, state="approved", accepted=old["issues"]).json()["accepted"] == old["issues"]
    state = client.get(base).json()
    assert [len(state[name]) for name in ("found", "approved", "rejected")] == [0, 2, 0]


def test_a_doi_of_another_paper_can_never_be_approved(client, base, web):
    online(client, base)
    web.openalex = [openalex()]
    web.registry = {"10.1234/a": crossref(title="Deep learning", author=[{"family": "LeCun"}])}
    [paper] = search(client, base)["found"]
    body = {"state": "approved", "accepted": paper["issues"]}
    assert client.post(f"{base}/sources/{paper['id']}/decision", json=body).status_code == 409


def test_decisions_survive_the_next_search(client, base, web):
    online(client, base)
    web.crossref = [crossref(), crossref("10.1234/b", "Pakan Ikan Otomatis di Kolam"), crossref("10.1234/c", "Suhu Kolam Ikan Nila")]
    first, second, _ = search(client, base)["found"]
    client.post(f"{base}/sources/{first['id']}/decision", json={"state": "approved"})
    client.post(f"{base}/sources/{second['id']}/decision", json={"state": "rejected"})
    web.crossref[0]["updated-by"] = [{"type": "retraction", "DOI": "10.1234/r"}]
    state = search(client, base)
    assert [paper["id"] for paper in state["approved"]] == [first["id"]]
    # Retracted since it was approved: shown, because the user never accepted that.
    assert state["approved"][0]["issues"] and not state["approved"][0]["accepted"]
    assert [paper["id"] for paper in state["rejected"]] == [second["id"]]
    assert (len(state["found"]), state["run"]["known"]) == (1, 2)


def test_changing_the_rules_changes_what_fits(client, base, web):
    online(client, base)
    web.openalex = [openalex(doi=None)]
    assert search(client, base)["found"][0]["issues"] == []
    online(client, base, require_doi=True, kinds=["buku"])
    assert client.get(base).json()["found"][0]["issues"] == ["jenis: artikel jurnal", "tidak punya DOI"]


def test_a_catalogue_that_is_down_is_named(client, base, web):
    online(client, base)
    web.crossref = [crossref()]
    web.openalex = None
    state = search(client, base)
    assert len(state["found"]) == 1 and state["run"]["problems"] == ["OpenAlex tidak merespons."]
    web.crossref = web.doaj = None
    client.post(f"{base}/search", json={"topic": "air kolam"})
    state = finish(client, base)
    assert "koneksi internet" in state["error"] and len(state["found"]) == 1  # The old result stays.


def test_references_are_checked_against_the_catalogues(client, base, web):
    online(client, base)
    web.registry = {"10.1234/a": crossref()}
    web.crossref = [crossref("10.1234/b", "Pakan Ikan Otomatis di Kolam", 2020), crossref()]
    text = f"""[1] Santoso, B. (2023). {TITLE}. Jurnal Teknologi. https://doi.org/10.1234/A.
[2] Santoso, B. (2018). Pakan Ikan Otomatis di Kolam. Jurnal Teknologi.
[3] Wijaya, R. (2021). Blockchain Kuantum untuk Lele. https://doi.org/10.9999/palsu
[4] Wijaya, R. (2021). Blockchain Kuantum untuk Lele. doi:10.1234/a
[5] 10.1234/a
[6] {TITLE}, 2023"""
    state = check(client, base, text)
    items = state["run"]["references"]
    assert [item["status"] for item in items] == ["match", "differs", "not_found", "wrong_doi", "match", "match"]
    assert items[1]["differences"] == ["tahun yang terdaftar: 2020"]
    assert items[0]["source_id"] == items[4]["source_id"] and items[2]["source_id"] is None
    assert len(state["found"]) == 2


def test_no_answer_is_not_the_same_as_not_found(client, base, web):
    online(client, base)
    web.doaj = None
    state = check(client, base, "Wijaya, R. (2021). Blockchain Kuantum untuk Lele. Jurnal Air.")
    assert "koneksi internet" in state["error"]
    web.registry = {"10.1234/a": crossref()}
    state = check(client, base, "Wijaya, R. (2021). Blockchain Kuantum untuk Lele. Jurnal Air.\n10.1234/a")
    assert [item["status"] for item in state["run"]["references"]] == ["unchecked", "match"]


@pytest.mark.parametrize(
    "answers, tries, used_up",
    [
        ([(429, {}), (200, {})], 2, None),
        ([(503, {})] * 3, 3, False),
        ([(429, {"x-ratelimit-remaining": "0"})], 1, True),
        ([(400, {})], 1, False),
    ],
)
def test_a_busy_service_is_asked_again(monkeypatch, answers, tries, used_up):
    asked = []

    def get(url, **_):
        status, headers = answers[len(asked)]
        asked.append(url)
        return httpx.Response(status, headers=headers, json={"results": []}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(catalogs, "_PAUSE", dict.fromkeys(catalogs.NAMES, 0))
    monkeypatch.setattr(catalogs, "_RETRIES", (0, 0, 0))
    if used_up is None:
        assert catalogs.search("openalex", "air") == []
    else:
        with pytest.raises(catalogs.Unavailable) as failure:
            catalogs.search("openalex", "air")
        assert failure.value.used_up is used_up
    assert len(asked) == tries


def test_too_many_references_are_refused(client, base, web):
    online(client, base)
    assert client.post(f"{base}/check", json={"text": "10.1038/nature14539\n" * 31}).status_code == 422


def test_doi_org_is_only_followed_to_registries(monkeypatch):
    asked = []

    def get(url, **_):
        asked.append(url)
        headers = {"location": "https://192.168.1.1/admin"}
        return httpx.Response(302, headers=headers, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(catalogs, "_PAUSE", dict.fromkeys(catalogs.NAMES, 0))
    with pytest.raises(catalogs.Unavailable):
        catalogs._resolve("10.1234/a")
    assert asked == ["https://doi.org/10.1234/a"]


def test_text_from_the_internet_is_cleaned():
    paper = catalogs.from_crossref(crossref(title="<i>Air</i> &amp;amp; Ikan\n Nila", abstract="<jats:p>Abstrak: pH &lt;7</jats:p>"))
    assert (paper["title"], paper["abstract"]) == ("Air & Ikan Nila", "pH <7")
    assert catalogs.web_address("javascript:alert(1)") is None
    odd = openalex(doi=None, primary_location={"landing_page_url": "javascript:alert(1)"})
    assert catalogs.from_openalex(odd)["url"] == "https://openalex.org/W1"
    # One broken entry does not hide the rest.
    assert len(catalogs._all(catalogs.from_doaj, [{}, {"bibjson": {"title": "Air"}}])) == 1


@pytest.mark.parametrize(
    "doi, kind", [("10.1234/a", "jurnal"), ("10.5281/zenodo.1", "lainnya"), ("10.48550/arxiv.1", "pracetak")]
)
def test_a_self_uploaded_file_is_not_called_a_journal_article(doi, kind):
    assert catalogs.from_openalex(openalex(doi=doi))["kind"] == kind


@pytest.mark.parametrize(
    "text, doi",
    [
        ("https://doi.org/10.1038/NATURE14539.", "10.1038/nature14539"),
        ("(doi: 10.1016/S0140-6736(97)11096-0).", "10.1016/s0140-6736(97)11096-0"),
        ("10.26740/ifi.v13n1.p27-33), hlm. 2", "10.26740/ifi.v13n1.p27-33"),
        ("versi 10.2 dari aplikasi", None),
    ],
)
def test_dois_are_found_in_text(text, doi):
    assert catalogs.find_doi(text) == doi


def test_references_are_split_by_line_or_paragraph():
    assert research_agent.split_references("1. Satu dua tiga\n2. Empat lima enam") == ["Satu dua tiga", "Empat lima enam"]
    assert research_agent.split_references("Satu dua\ntiga\n\nEmpat\nlima enam") == ["Satu dua tiga", "Empat lima enam"]


def test_approved_sources_export_for_mendeley(client, base, web):
    online(client, base)
    web.crossref = [crossref(), crossref("10.1234/b", "Pakan Ikan Otomatis di Kolam")]
    first, _ = search(client, base)["found"]
    client.post(f"{base}/sources/{first['id']}/decision", json={"state": "approved"})
    text = client.get(f"{base}/ris").text
    assert text.count("TY  - JOUR") == 1 and "Pakan" not in text
    for line in (f"TI  - {TITLE}", "AU  - Santoso, Budi", "PY  - 2023", "SP  - 1", "EP  - 9", "DO  - 10.1234/a"):
        assert line + "\r\n" in text


def test_a_stopped_search_changes_nothing(web):
    job = Job()
    job.stop.set()
    assert research_agent.find("air kolam", job) == {}
    assert web.asked == []
