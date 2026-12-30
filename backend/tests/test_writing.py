import io
import json
import time

import docx
import pytest

from app import ai, citations, claims, template_agent, writing_agent
from app.db import connect

from .test_research import crossref, web  # noqa: F401 (fixture)
from .test_search import fake_ai, project, read_all  # noqa: F401 (fixtures)

OXYGEN = "Oksigen terlarut turun saat suhu naik"
SENTENCE = {"source": 1, "quote": OXYGEN, "text": "Kenaikan suhu menurunkan kadar oksigen."}
CHAPTER = {"document": "Kualitas Air Sungai", "wish": ""}


@pytest.fixture
def model(monkeypatch, fake_ai):  # noqa: F811
    class Model:
        details = {"kind": "published", "title": "Pendahuluan penelitian", "authors": [], "year": 0}
        paragraphs = [[SENTENCE]]
        missing: list[int] = []
        topics: list[dict] = []
        verdict = "supported"
        proof = {"source": 0, "quote": ""}
        queries = ["oksigen terlarut suhu"]

    fake = Model()
    fake.asked = {}

    def ask_json(instructions, question, *_, **__):
        if instructions in (claims.REVIEW_INSTRUCTIONS, claims.RECHECK_INSTRUCTIONS):
            return {"verdict": fake.verdict, "claim_parts": []}
        asked = json.loads(question)
        fake.asked.setdefault(instructions, []).append(asked)
        if instructions == writing_agent.DETAILS_INSTRUCTIONS:
            return fake.details
        if instructions == writing_agent.PLAN_INSTRUCTIONS:
            return {"queries": fake.queries, "topics": fake.topics if asked["topics_wanted"] else []}
        if instructions == writing_agent.FIND_INSTRUCTIONS:
            return fake.proof
        # Points at the source sentence that holds the wanted quote.
        lines = {line: key for part in asked["sources"] for key, line in part["sentences"].items()}

        def proof(sentence):
            return next((key for line, key in lines.items() if sentence["quote"] and sentence["quote"] in line), "0")

        paragraphs = [[{"proof": proof(s), "text": s["text"]} for s in p] for p in fake.paragraphs]
        return {"found": bool(paragraphs), "paragraphs": paragraphs, "missing": fake.missing}

    monkeypatch.setattr(ai, "ask_json", ask_json)
    monkeypatch.setattr(ai, "chat_is_loaded", lambda: True)
    return fake


@pytest.fixture
def ready(client, project, model):  # noqa: F811
    """A project with read documents and the skripsi template."""
    read_all(client, project)
    client.post(f"/api/projects/{project['id']}/template", json={"key": "skripsi"})
    return f"/api/projects/{project['id']}/writing"


def wait(client, url):
    for _ in range(300):
        status = client.get(url).json()
        if not status["running"]:
            return status
        time.sleep(0.03)
    raise AssertionError("did not finish")


def chapter(client, url, title="Tinjauan Pustaka"):
    return next(c for c in client.get(url).json()["chapters"] if c["title"] == title)


def draft(client, url, title="Tinjauan Pustaka", **more):
    position = chapter(client, url, title)["position"]
    answer = client.post(f"{url}/drafts", json={**CHAPTER, "chapter": position, **more})
    assert answer.status_code == 202, answer.text
    status = wait(client, url)
    assert status["error"] is None
    return status["drafts"][0]


def sentences(shown):
    return [s for section in shown["sections"] for paragraph in section["paragraphs"] for s in paragraph]


def change(client, url, shown, sentence, **what):
    answer = client.post(f"{url}/drafts/{shown['id']}/sentences/{sentence['id']}", json=what)
    assert answer.status_code == 202, answer.text
    status = wait(client, url)
    assert status["error"] is None
    return status["drafts"][0]


def use(client, url, path, on, **details):
    document = next(d for d in client.get(url).json()["documents"] if d["path"] == path)
    body = {key: document[key] for key in ("folder_id", "path", "title", "authors", "year", "venue")}
    answer = client.put(f"{url}/documents", json={**body, "use": on, **details})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_draft_follows_the_template_and_cites_page_and_file(client, ready, model):
    shown = draft(client, ready)
    assert (shown["title"], shown["number"], shown["open"]) == ("Tinjauan Pustaka", 2, 0)
    assert [(s["title"], s["state"]) for s in shown["sections"]] == [
        ("Penelitian Terdahulu", "text"),
        ("Landasan Teori", "empty"),  # The same proof is not used twice.
        ("Kerangka Pemikiran", "own"),
        ("Hipotesis", "own"),
    ]
    source = shown["sources"][0]
    assert (source["place"]["path"], source["place"]["page"], source["place"]["available"]) == ("jurnal/air.pdf", 2, True)
    assert source["citation"]["ieee"] == "[1]"
    assert "[lengkapi: penulis, tahun, nama jurnal atau penerbit, file air.pdf]" in shown["references"]["apa"][0]
    assert chapter(client, ready)["draft_id"] == shown["id"]


def test_unsupported_sentences_are_flagged(client, ready, model):
    model.paragraphs = [
        [SENTENCE, {"source": 0, "quote": "", "text": "Hal ini penting."}],
    ]
    shown = draft(client, ready)
    assert [s["problem"] for s in sentences(shown)] == ["no_source", None]
    assert shown["open"] == 1
    model.paragraphs = [[{**SENTENCE, "text": "Oksigen turun 45 persen."}]]
    assert sentences(draft(client, ready))[0]["problem"] == "number"
    model.verdict = "not_in_source"
    model.paragraphs = [[SENTENCE]]
    assert sentences(draft(client, ready))[0]["problem"] == "support"


def test_a_forgotten_source_is_looked_up_before_flagging(client, ready, model):
    model.paragraphs = [[{"source": 0, "quote": "", "text": "Oksigen berkurang di air hangat."}]]
    model.proof = {"source": 1, "quote": OXYGEN}
    found = sentences(draft(client, ready))
    assert [(s["problem"], s["quote"]) for s in found] == [(None, OXYGEN)] and "proven" not in found[0]


def test_what_the_sources_do_not_cover_is_named(client, ready, model):
    model.missing = [3]
    section = draft(client, ready)["sections"][0]
    assert section["missing"] == ["Tabel perbandingan bila penelitiannya banyak"]


def test_theory_is_split_into_topics_that_are_marked_as_the_ais_idea(client, ready, model):
    model.topics = [
        {"title": "Oksigen Terlarut", "queries": ["oksigen terlarut suhu", "dissolved oxygen"]},
        {"title": "Landasan teori", "queries": ["x", "y"]},
        {"title": "Resep Rendang", "queries": ["rendang santan", "beef stew"]},
    ]
    sections = draft(client, ready)["sections"]
    assert [(s["title"], s["level"], s["by_ai"], s["state"]) for s in sections[1:4]] == [
        ("Landasan Teori", 2, False, "heading"),
        ("Oksigen Terlarut", 3, True, "empty"),
        ("Resep Rendang", 3, True, "empty"),
    ]


def test_only_chapters_that_rest_on_sources_can_be_drafted(client, ready):
    status = client.get(ready).json()
    assert [c["title"] for c in status["chapters"]] == ["Pendahuluan", "Tinjauan Pustaka"]
    own = {s["title"]: s["own"] for s in status["chapters"][0]["sections"]}
    assert own["Latar Belakang"] is False and own["Rumusan Masalah"] and own["Tujuan Penelitian"]
    assert client.post(f"{ready}/drafts", json={**CHAPTER, "chapter": 18}).status_code == 404


@pytest.mark.parametrize(
    "key, titles",
    [
        ("makalah", ["Pendahuluan", "Pembahasan"]),
        ("laporan_praktikum", ["Dasar Teori"]),
        ("artikel_ilmiah", ["Pendahuluan", "Tinjauan Pustaka"]),
    ],
)
def test_results_and_methods_are_never_offered(key, titles):
    found = writing_agent.chapters(template_agent.library()[key]["sections"])
    assert [c["title"] for c in found] == titles


def test_unknown_parts_of_a_method_chapter_are_the_students_own():
    base = {"required": True, "numbered": True, "open": False, "purpose": "", "contents": [], "aliases": []}
    sections = [{**base, "title": t, "level": n} for t, n in [("Metodologi Penelitian", 1), ("Diagram Alir", 2), ("Teori Sensor", 1)]]
    assert [c["title"] for c in writing_agent.chapters(sections)] == ["Teori Sensor"]


def test_details_the_document_does_not_contain_are_dropped(client, ready, model):
    model.details = {"kind": "published", "title": "Buku Karangan", "authors": ["Budi Palsu", "Abstrak"], "year": 2019}
    client.post(f"{ready}/documents/read")
    document = wait(client, ready)["documents"][1]
    assert (document["title"], document["authors"], document["year"], document["by"]) == ("", [], None, "ai")
    assert document["missing"] == ["penulis", "tahun", "judul"]


def test_data_files_and_own_drafts_are_not_sources_at_first(client, ready, model):
    model.details = {**model.details, "kind": "own"}
    client.post(f"{ready}/documents/read")
    assert {d["path"]: (d["kind"], d["use"]) for d in wait(client, ready)["documents"]} == {
        "bab2.docx": ("own", False), "data.csv": ("data", False), "jurnal/air.pdf": ("own", False),
    }
    answer = client.post(f"{ready}/drafts", json={**CHAPTER, "chapter": chapter(client, ready)["position"]})
    assert answer.status_code == 409 and "Belum ada sumber" in answer.json()["detail"]


def test_details_typed_by_the_user_are_used_and_kept(client, ready, model, research):
    draft(client, ready)
    changed = use(client, ready, "jurnal/air.pdf", True, title="Air Sungai", authors=["Budi Santoso", "Sari"], year=2021, venue="Jurnal Air")
    assert (changed["by"], changed["missing"]) == ("user", [])
    shown = client.get(ready).json()["drafts"][0]
    assert shown["sources"][0]["citation"]["apa"] == "(Santoso & Sari, 2021)"
    assert shown["references"]["apa"] == ["Santoso, B., & Sari. (2021). Air Sungai. Jurnal Air."]
    client.post(f"{ready}/documents/read")
    assert next(d for d in wait(client, ready)["documents"] if d["path"] == "jurnal/air.pdf")["by"] == "user"


def test_a_source_that_is_switched_off_is_flagged_even_after_confirming(client, ready, model):
    shown = draft(client, ready)
    use(client, ready, "jurnal/air.pdf", False)
    shown = client.get(ready).json()["drafts"][0]
    assert (sentences(shown)[0]["problem"], shown["open"]) == ("withdrawn", 1)
    shown = change(client, ready, shown, sentences(shown)[0], action="confirm")
    assert shown["open"] == 1


def test_files_left_out_are_not_searched(client, ready, model):
    draft(client, ready)
    use(client, ready, "jurnal/air.pdf", False)
    model.asked.clear()
    client.post(f"{ready}/drafts", json={**CHAPTER, "chapter": chapter(client, ready)["position"]})
    wait(client, ready)
    seen = [s["from"] for asked in model.asked.get(writing_agent.WRITE_INSTRUCTIONS, []) for s in asked["sources"]]
    assert "jurnal/air.pdf" not in seen


def test_changing_confirming_and_deleting_a_sentence(client, ready, model):
    model.paragraphs = [[SENTENCE, {"source": 0, "quote": "", "text": "Hal ini penting."}]]
    shown = draft(client, ready)
    second, first = sentences(shown)[:2]  # Linking sentences come before the studies.
    shown = change(client, ready, shown, second, action="confirm")
    assert sentences(shown)[0]["confirmed"] and shown["open"] == 0
    # A new wording is checked again; a number that is not in the source is noticed.
    shown = change(client, ready, shown, first, action="check", text="Oksigen turun 80 persen.")
    assert (sentences(shown)[1]["text"], sentences(shown)[1]["problem"]) == ("Oksigen turun 80 persen.", "number")
    shown = change(client, ready, shown, first, action="check", text="Oksigen turun.")
    assert sentences(shown)[1]["problem"] is None
    shown = change(client, ready, shown, first, action="delete")
    assert [s["id"] for s in sentences(shown)] == [second["id"]] and shown["sources"] == []


def test_a_source_can_be_found_for_a_sentence_without_one(client, ready, model):
    model.paragraphs = [[SENTENCE, {"source": 0, "quote": "", "text": "Oksigen terlarut turun."}]]
    shown = draft(client, ready)
    lonely = sentences(shown)[0]
    assert sentences(change(client, ready, shown, lonely, action="check"))[0]["problem"] == "no_source"
    model.proof = {"source": 1, "quote": OXYGEN}  # The search for this sentence puts it first.
    found = sentences(change(client, ready, shown, lonely, action="check"))[0]
    assert (found["problem"], found["quote"], found["source"]) == (None, OXYGEN, 1)


def test_a_section_is_rewritten_alone(client, ready, model):
    shown = draft(client, ready)
    model.paragraphs = [[{**SENTENCE, "text": "Air hangat menyimpan lebih sedikit oksigen."}]]
    url = f"{ready}/drafts/{shown['id']}/sections"
    assert client.post(f"{url}/0", json={"wish": "bahas suhu"}).status_code == 202
    status = wait(client, ready)
    assert sentences(status["drafts"][0])[0]["text"] == "Air hangat menyimpan lebih sedikit oksigen."
    assert model.asked[writing_agent.WRITE_INSTRUCTIONS][-1]["wish_of_the_student"] == "bahas suhu"
    model.queries = ["rendang santan"]
    client.post(f"{url}/0", json={})
    status = wait(client, ready)
    assert "tidak diubah" in status["error"] and sentences(status["drafts"][0])
    assert client.post(f"{url}/2", json={}).status_code == 404  # The student's own section.


ABSTRACT = "Oksigen terlarut suhu kolam: oksigen turun ketika suhu naik."


def approve(client, project_id, record):
    with connect() as db:
        db.execute(
            "INSERT INTO sources (project_id, key, position, state, data) VALUES (?, ?, 0, 'approved', ?)",
            (project_id, record["doi"], json.dumps(record)),
        )


def paper(**more):
    from app.catalogs import from_crossref

    return {**from_crossref(crossref(abstract=ABSTRACT)), "check": "verified", "registered_title": None, **more}


def set_mode(client, project, mode, **rules):  # noqa: F811
    body = {"mode": mode, "rules": {"year_from": None, "kinds": ["jurnal"], "require_doi": False, **rules}}
    assert client.put(f"/api/projects/{project['id']}/research/settings", json=body).status_code == 200


def seen_sources(model):
    return [s["from"] for asked in model.asked[writing_agent.WRITE_INSTRUCTIONS] for s in asked["sources"]]


def test_approved_papers_are_used_only_in_the_modes_that_allow_them(client, project, ready, model):  # noqa: F811
    record = paper()
    approve(client, project["id"], record)
    draft(client, ready)
    assert record["title"] not in seen_sources(model)  # "lokal" is where a project starts.
    set_mode(client, project, "gabungan")
    model.paragraphs = [[{"source": 1, "quote": "oksigen turun ketika suhu naik", "text": "Oksigen menurun."}]]
    shown = draft(client, ready)
    assert record["title"] in seen_sources(model)
    cited = next(s for s in shown["sources"] if s["place"] is None)
    assert (cited["citation"]["apa"], cited["url"]) == ("(Santoso, 2023)", "https://doi.org/10.1234/a")
    # Back to local documents only: what rests on the paper is no longer allowed.
    set_mode(client, project, "lokal")
    assert sentences(client.get(ready).json()["drafts"][0])[0]["problem"] == "withdrawn"


def test_papers_outside_the_criteria_or_retracted_are_held_back(client, project, ready, model):  # noqa: F811
    approve(client, project["id"], paper(retracted=True))
    set_mode(client, project, "gabungan")
    status = client.get(ready).json()
    assert (status["papers"], len(status["held_back"])) == ([], 1)


def test_papers_only_fill_gaps_when_documents_come_first(client, project, ready, monkeypatch):  # noqa: F811
    def passages(*names):
        return [{"folder_id": 1, "path": name, "text": f"{name} {n}", "start": 0} for name in names for n in range(4)]

    library = writing_agent.Library(project["id"], "dasar", set(), {"k": paper()})
    monkeypatch.setattr(writing_agent.index, "keyword_search", lambda *_, **__: [])
    monkeypatch.setattr(writing_agent.index, "search", lambda *_, **__: passages("a", "b", "c"))
    found = library.find(["oksigen terlarut suhu"])
    assert len(found) == 9 and not any(source.get("paper") for source in found)  # At most 3 of each file.
    monkeypatch.setattr(writing_agent.index, "search", lambda *_, **__: passages("a"))
    assert any(source.get("paper") for source in library.find(["oksigen terlarut suhu"]))


def test_a_file_of_an_approved_paper_gets_its_details(client, project, ready, model, research):  # noqa: F811
    record = paper(title="Oksigen terlarut turun saat suhu naik")
    approve(client, project["id"], record)
    set_mode(client, project, "gabungan")
    client.post(f"{ready}/documents/read")
    document = next(d for d in wait(client, ready)["documents"] if d["path"] == "jurnal/air.pdf")
    assert (document["by"], document["authors"], document["year"]) == ("paper", ["Santoso, Budi"], 2023)


def test_the_word_file_marks_doubts_and_lists_references(client, ready, model):
    model.paragraphs = [[SENTENCE, {"source": 0, "quote": "", "text": "Hal ini penting."}]]
    shown = draft(client, ready)
    use(client, ready, "jurnal/air.pdf", True, title="Air Sungai", authors=["Budi Santoso"], year=2021, venue="Jurnal Air")
    answer = client.get(f"{ready}/drafts/{shown['id']}/docx", params={"style": "apa"})
    assert 'filename="draf-bab-2.docx"' in answer.headers["content-disposition"]
    file = docx.Document(io.BytesIO(answer.content))
    headings = [p.text.strip() for p in file.paragraphs if p.style.name.startswith("Heading")]
    assert headings == ["Tinjauan Pustaka", "Penelitian Terdahulu", "Landasan Teori", "Kerangka Pemikiran", "Hipotesis", "Daftar Pustaka"]
    text = "\n".join(p.text for p in file.paragraphs)
    assert "Hal ini penting. [perlu sumber]\nKenaikan suhu menurunkan kadar oksigen (Santoso, 2021)." in text
    marked = [run.text for p in file.paragraphs for run in p.runs if run.font.highlight_color]
    assert marked == ["Hal ini penting.", " [perlu sumber]"]
    assert file.paragraphs[-1].text == "Santoso, B. (2021). Air Sungai. Jurnal Air."
    assert '<w:start w:val="2"/><w:numFmt w:val="upperRoman"/>' in file.part.numbering_part.element.xml.replace("\n", "").replace("  ", "")
    ieee = docx.Document(io.BytesIO(client.get(f"{ready}/drafts/{shown['id']}/docx", params={"style": "ieee"}).content))
    assert "oksigen [1]." in "\n".join(p.text for p in ieee.paragraphs)


def test_moving_a_file_keeps_the_citation(client, project, ready, model):  # noqa: F811
    from app import index

    shown = draft(client, ready)
    place = shown["sources"][0]["place"]
    (folder,) = [f["path"] for f in project["folders"]]
    from pathlib import Path

    (Path(folder) / "jurnal" / "air.pdf").rename(Path(folder) / "pindah.pdf")
    index.rename_file(project["id"], place["folder_id"], "jurnal/air.pdf", "pindah.pdf")
    shown = client.get(ready).json()["drafts"][0]
    assert shown["sources"][0]["place"]["path"] == "pindah.pdf" and shown["open"] == 0


def test_withdrawing_the_folder_flags_the_draft(client, project, ready, model):  # noqa: F811
    draft(client, ready)
    client.delete(f"/api/projects/{project['id']}/folders/{project['folders'][0]['id']}")
    shown = client.get(ready).json()["drafts"][0]
    assert sentences(shown)[0]["problem"] == "withdrawn" and not shown["sources"][0]["place"]["available"]


def test_other_projects_cannot_reach_a_draft(client, ready, model):
    shown = draft(client, ready)
    other = client.post("/api/projects", json={"name": "Lain", "doc_type": "skripsi"}).json()["id"]
    url = f"/api/projects/{other}/writing/drafts/{shown['id']}"
    assert client.get(f"{url}/docx").status_code == 404
    assert client.post(f"{url}/sentences/1", json={"action": "delete"}).status_code == 404
    client.delete(url)
    assert client.get(ready).json()["drafts"]


def test_notes_about_secondary_and_copied_sentences():
    quote = "Menurut Sari (2020), kadar oksigen dalam air sungai turun ketika suhu air sungai naik pada siang hari"
    assert writing_agent.notes({"quote": quote, "text": "Oksigen turun."}) == ["secondary"]
    assert writing_agent.notes({"quote": "Data (n = 30) dan 2020 titik.", "text": "Ada data."}) == []
    copied = "Kadar oksigen dalam air sungai turun ketika suhu air sungai naik."
    assert writing_agent.notes({"quote": quote, "text": copied}) == ["secondary", "copied"]


def test_a_source_that_says_this_study_is_not_the_students_study():
    quote = "Penelitian ini memakai tiga kolam"
    said = writing_agent._sentence(f"{quote}.", (1, quote), [{"path": "a", "text": quote}])
    assert (said["text"], said["problem"]) == ("Sebuah penelitian memakai tiga kolam.", None)


def test_each_earlier_study_gets_its_own_paragraph():
    sources = [{"folder_id": 1, "path": "a", "text": "1"}, {"paper": "k", "path": "b", "text": "2"}, {"folder_id": 1, "path": "a", "text": "3"}]
    mixed = [[{"source": 1}, {"source": 2}], [{"source": None}, {"source": 3}]]
    assert writing_agent._by_study(mixed, sources) == [[{"source": None}], [{"source": 1}, {"source": 3}], [{"source": 2}]]


def test_passages_are_cut_into_sentences_and_rows():
    text = "Menurut Dr. Sari, air sungai\nitu keruh sekali (lihat No. 3). Kadarnya 2,5 mg/L. Sampel diambil pagi hari."
    assert writing_agent._sentences(text) == [
        "Menurut Dr. Sari, air sungai itu keruh sekali (lihat No. 3).", "Kadarnya 2,5 mg/L. Sampel diambil pagi hari.",
    ]
    assert writing_agent._sentences("Lokasi | pH\nHulu | 7,1") == ["Lokasi | pH", "Hulu | 7,1"]


def work(**more):
    empty = {"title": "", "authors": [], "year": None, "venue": "", "volume": "", "issue": "", "pages": "", "publisher": "", "doi": "", "file": ""}
    return {**empty, **more}


def test_citation_styles():
    full = work(title="Sensor pH", authors=["Santoso, Budi", "Sari Dewi", "Kementerian Kesehatan"], year=2021,
                venue="Jurnal Air", volume="3", issue="2", pages="1-9", doi="10.1234/a")  # fmt: skip
    twin = work(title="Air Bersih", authors=["Santoso, Budi", "Lain Orang", "Ani"], year=2021, publisher="ITB")
    again = {**full, "file": "x.pdf"}
    nobody = work(file="scan.pdf")
    cited = citations.cite([full, twin, again, nobody])
    assert [m["apa"] for m in cited["marks"]] == ["(Santoso dkk., 2021b)", "(Santoso dkk., 2021a)", "(Santoso dkk., 2021b)", "(scan.pdf, t.t.)"]
    assert [m["ieee"] for m in cited["marks"]] == ["[1]", "[2]", "[1]", "[3]"]
    apa, ieee = cited["references"]["apa"], cited["references"]["ieee"]
    assert "Santoso, B., Dewi, S., & Kementerian Kesehatan. (2021b). Sensor pH. Jurnal Air, 3(2), 1-9. https://doi.org/10.1234/a" in apa
    assert ieee[0] == "[1] B. Santoso, S. Dewi dan Kementerian Kesehatan, “Sensor pH,” Jurnal Air, vol. 3, no. 2, hlm. 1-9, 2021. doi: 10.1234/a"
    assert "lengkapi: penulis, tahun, judul" in ieee[2]


JOURNAL = "Sensor Air Murah\nSiti Musa’adah1*, Budi Santoso2, Wandani3\n1,2,3Universitas Contoh, Indonesia\nVol. 12 No. 1 2024"


@pytest.mark.parametrize(
    ("read", "kept"),
    [
        (["Siti Musa’adah", "Budi Santoso", "Wandani"], ["Siti Musa’adah", "Budi Santoso", "Wandani"]),
        (["Siti Musa’adah1*", "Budi Santoso2"], ["Siti Musa’adah", "Budi Santoso"]),
        # Leaving out only the name that is not there would give a wrong citation.
        (["Siti Musa’adah", "Rudi Karangan"], []),
        (["Siti Musa’adah", "Abstrak"], ["Siti Musa’adah"]),
    ],
)
def test_names_with_the_number_of_a_university(monkeypatch, model, read, kept):
    monkeypatch.setattr(writing_agent.index, "passages_of", lambda *_: [{"text": JOURNAL}])
    model.details = {"kind": "published", "title": "Sensor Air Murah", "authors": read, "year": 2024}
    details = writing_agent.read_details(1, 1, "air.pdf", [])
    assert (details["authors"], details["year"], details["title"]) == (kept, 2024, "Sensor Air Murah")
