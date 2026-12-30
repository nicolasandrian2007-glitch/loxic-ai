import io
import os

import docx
import pytest

from app import ai, template_agent
from app.errors import AppError
from app.outline import Heading, normalise, read_outline, strip_number
from app.readers import read_whole_document
from app.template_agent import compare, library

from .samples import make_pdf
from .test_search import fake_ai, read_all, search  # noqa: F401

BODY = "Paragraf ini berisi cukup banyak kata supaya bagian ini tidak dianggap kosong oleh pemeriksaan susunan bab."


@pytest.fixture
def no_ai(monkeypatch):
    monkeypatch.setattr(ai, "status", lambda *_: "no_ollama")


@pytest.fixture
def project(client, research, no_ai):
    for file in (research / "jurnal" / "ph-air.pdf", research / "Catatan.docx"):
        file.unlink()
    created = client.post("/api/projects", json={"name": "Air", "doc_type": "skripsi"}).json()
    return client.post(f"/api/projects/{created['id']}/folders", json={"path": str(research)}).json()


def url_of(project):
    return f"/api/projects/{project['id']}/template"


def wait(client, project):
    while (status := client.get(url_of(project)).json())["running"]:
        pass
    return status


def choose(client, project, key="makalah"):
    answer = client.post(url_of(project), json={"key": key})
    assert answer.status_code == 200, answer.text
    return answer.json()


def check(client, project, path):
    answer = client.post(f"{url_of(project)}/check", json={"folder_id": project["folders"][0]["id"], "path": path})
    assert answer.status_code == 202, answer.text
    status = wait(client, project)
    assert status["error"] is None
    return status["check"]


def by_title(result):
    return {item["title"]: item for item in result["items"]}


def write(path, *paragraphs):
    """Each paragraph is text, or (text, style)."""
    document = docx.Document()
    for paragraph in paragraphs:
        text, style = paragraph if isinstance(paragraph, tuple) else (paragraph, None)
        document.add_paragraph(text, style=style)
    document.save(path)


def outline_of(path):
    return [(h.title, h.level) for h in read_outline(read_whole_document(path)[0], template_agent._known_titles())]


# --- Reading headings ---


@pytest.mark.parametrize(
    ("raw", "plain"),
    [
        ("BAB II TINJAUAN PUSTAKA", "TINJAUAN PUSTAKA"),
        ("Bab 3: Metode", "Metode"),
        ("2.1. Dasar Teori", "Dasar Teori"),
        ("II.1 Bagian Awal", "Bagian Awal"),
        ("A. Latar Belakang", "Latar Belakang"),
        ("Internet of Things", "Internet of Things"),
        ("Ilmu Gizi", "Ilmu Gizi"),
        ("BAB II", "BAB II"),
    ],
)
def test_numbers_are_removed_from_titles(raw, plain):
    assert strip_number(raw) == plain


def test_titles_compare_without_capitals_and_marks():
    assert normalise("BAB V  Kesimpulan & Saran:") == "kesimpulan dan saran"


def test_word_headings_and_forgotten_styles(tmp_path):
    file = tmp_path / "draf.docx"
    write(
        file,
        ("BAB I\nPENDAHULUAN", "Heading 1"), ("1.1 Latar Belakang", "Heading 2"), BODY, ("Rumusan Masalah", "Heading 2"),
        "1. Bagaimana suhu memengaruhi pH?", BODY, "BAB II", "TINJAUAN PUSTAKA", BODY, "DAFTAR PUSTAKA", BODY,
    )
    assert outline_of(file) == [
        ("PENDAHULUAN", 1), ("Latar Belakang", 2), ("Rumusan Masalah", 2), ("TINJAUAN PUSTAKA", 1), ("DAFTAR PUSTAKA", 1),
    ]


def test_draft_typed_without_any_styles(tmp_path):
    file = tmp_path / "draf.docx"
    write(
        file,
        "DAFTAR ISI", "BAB I PENDAHULUAN\t1", "1.1 Latar Belakang ........ 1", "BAB I PENDAHULUAN", "1.1 Latar Belakang", BODY,
        "Pada Bab II akan dibahas teori.", "BAB II membahas teori yang dipakai.", "1.2 Rumusan Masalah", BODY,
        "A. Kebutuhan air per orang adalah 60 liter.",
    )
    assert outline_of(file) == [("DAFTAR ISI", 1), ("PENDAHULUAN", 1), ("Latar Belakang", 2), ("Rumusan Masalah", 2)]


def test_pdf_ignores_its_table_of_contents_and_repeated_page_headers(tmp_path):
    file = tmp_path / "draf.pdf"
    words = BODY.split()
    body = [" ".join(words[:8]), " ".join(words[8:])]
    make_pdf(
        file,
        [
            ["BAB I Pendahuluan 1", "1.1 Latar Belakang 1", "1.2 Rumusan Masalah 2", "BAB II Metode 3"],
            ["BAB I Pendahuluan", "1.1 Latar Belakang", *body],
            ["BAB I Pendahuluan", "1.2 Rumusan Masalah", *body],
            ["BAB II", "Metode", *body],
        ],
    )
    headings = read_outline(read_whole_document(file)[0], template_agent._known_titles())
    assert [(h.title, h.page) for h in headings] == [
        ("Pendahuluan", 2), ("Latar Belakang", 2), ("Rumusan Masalah", 3), ("Metode", 4),
    ]


@pytest.mark.parametrize(
    "description",
    [
        ["BAB I PENDAHULUAN", "Bab ini berisi latar belakang.", "BAB II METODE", "Bab ini memuat metode penelitian.", "BAB III HASIL", "Berisi hasil."],
        ["BAB I PENDAHULUAN: Bab ini berisi latar belakang.", "BAB II METODE: Bab ini memuat metode.", "BAB III HASIL Bab ini berisi hasil"],
        ["BAB I PENDAHULUAN", "Pendahuluan tentang latar belakang.", "BAB II METODE", "Tahapan dan alat yang dipakai."],
        ["1. BAB I PENDAHULUAN", "Bab ini berisi latar belakang.", "2. BAB II METODE", "Bab ini memuat metode penelitian."],
    ],
)
def test_describing_the_chapters_does_not_make_them_exist(tmp_path, description):
    file = tmp_path / "draf.docx"
    write(file, "BAB I PENDAHULUAN", "1.1 Latar Belakang", BODY, "1.2 Sistematika Penulisan", *description, "BAB II METODE", "Pada bab ini dibahas metode.", "2.1 Alat dan Bahan", BODY)
    assert outline_of(file) == [
        ("PENDAHULUAN", 1), ("Latar Belakang", 2), ("Sistematika Penulisan", 2), ("METODE", 1), ("Alat dan Bahan", 2),
    ]


# --- Comparing with a template ---


def section(title, level=1, **more):
    return {"title": title, "level": level, "required": True, "aliases": [], "open": False, "numbered": True, "purpose": "", **more}


def test_missing_empty_and_renamed_sections(no_ai):
    sections = [section("Pendahuluan"), section("Latar Belakang", 2), section("Tujuan", 2), section("Metode", aliases=["Metodologi"])]
    result = compare(sections, [Heading("PENDAHULUAN", 1, 0), Heading("Latar Belakng", 2, 1, words=50), Heading("Metodologi", 1, 2, words=3)])
    items = by_title(result)
    assert items["Latar Belakang"]["found"]["title"] == "Latar Belakng"  # A typing mistake.
    assert not items["Pendahuluan"]["empty"]  # Its subsection holds the text.
    assert items["Tujuan"]["found"] is None
    assert items["Metode"]["empty"]


def test_one_chapter_moved_flags_only_that_chapter(no_ai):
    sections = [section(name) for name in ("Pendahuluan", "Metode", "Hasil", "Penutup")]
    headings = [Heading(name, 1, n, words=50) for n, name in enumerate(("Pendahuluan", "Hasil", "Penutup", "Metode"))]
    assert [i["title"] for i in compare(sections, headings)["items"] if i["misplaced"]] == ["Metode"]


def test_subsection_in_the_wrong_chapter(no_ai):
    sections = [section("Pendahuluan"), section("Hipotesis", 2), section("Metode")]
    headings = [Heading("Pendahuluan", 1, 0, words=50), Heading("Metode", 1, 1, words=50), Heading("Hipotesis", 2, 2, words=50)]
    assert by_title(compare(sections, headings))["Hipotesis"]["misplaced"]


def test_combined_heading_covers_both_sections(no_ai):
    sections = [section("Penutup"), section("Kesimpulan", 2), section("Saran", 2)]
    headings = [Heading("Penutup", 1, 0), Heading("Kesimpulan dan Saran", 2, 1, words=50)]
    result = compare(sections, headings)
    assert all(item["found"] and not item["misplaced"] for item in result["items"]) and result["extra"] == []


def test_own_topics_are_only_expected_in_open_chapters(no_ai):
    sections = [section("Pendahuluan"), section("Tinjauan Pustaka"), section("Landasan Teori", 2, open=True)]
    headings = [
        Heading("Pendahuluan", 1, 0, words=50), Heading("Cerita Singkat", 2, 1, words=50),
        Heading("Tinjauan Pustaka", 1, 2), Heading("Landasan Teori", 2, 3, words=50), Heading("Sensor pH", 2, 4, words=50),
    ]
    assert [extra["title"] for extra in compare(sections, headings)["extra"]] == ["Cerita Singkat"]


def test_ai_matches_other_wording_but_cannot_invent_a_heading(monkeypatch):
    monkeypatch.setattr(ai, "status", lambda *_: "ready")
    monkeypatch.setattr(ai, "ask_json", lambda *_, **__: {"H1": 2, "H2": 99, "H3": 2})
    sections = [section("Pendahuluan"), section("Metode"), section("Hasil"), section("Penutup")]
    result = compare(sections, [Heading(title, 1, n, words=50) for n, title in enumerate(("Pendahuluan", "Cara Kami Bekerja", "Sungai", "Desa"))])
    items = by_title(result)
    assert items["Metode"]["found"]["title"] == "Cara Kami Bekerja" and items["Metode"]["by_ai"]
    assert items["Hasil"]["found"] is None and items["Penutup"]["found"] is None


# --- Through the API ---


@pytest.mark.parametrize("key", list(library()))
@pytest.mark.parametrize("guide", [True, False])
def test_exported_template_has_every_section_and_counts_as_empty(client, project, research, key, guide):
    template = choose(client, project, key)
    answer = client.get(f"{url_of(project)}/docx", params={"guide": guide})
    assert answer.status_code == 200
    (research / "unduhan.docx").write_bytes(answer.content)
    result = check(client, project, "unduhan.docx")
    assert all(item["found"] and not item["misplaced"] for item in result["items"])
    # The guidance is not the student's own text.
    assert all(item["empty"] for item in result["items"] if item["title"] != "Daftar Isi")
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(answer.content)).paragraphs)
    assert (template["sections"][-1]["purpose"] in text) == guide


def test_export_uses_the_chosen_format(client, project):
    template = choose(client, project)
    template["format"] |= {"font": "Arial", "size": 11, "left": 3.5, "spacing": 2}
    template["title"] = "Kualitas\x07 Air"
    assert client.put(url_of(project), json=template).json()["title"] == "Kualitas Air"
    document = docx.Document(io.BytesIO(client.get(f"{url_of(project)}/docx").content))
    normal = document.styles["Normal"]
    assert (normal.font.name, normal.font.size.pt, normal.paragraph_format.line_spacing) == ("Arial", 11, 2)
    assert round(document.sections[-1].left_margin.cm, 1) == 3.5
    assert document.core_properties.author == ""


def test_guidance_is_never_found_as_a_source(client, project, research, fake_ai):  # noqa: F811
    choose(client, project)
    (research / "unduhan.docx").write_bytes(client.get(f"{url_of(project)}/docx").content)
    read_all(client, project)
    assert not any("Tujuan bagian ini" in result["text"] for result in search(client, project, "tujuan bagian ini"))


def test_check_follows_the_file_and_notices_changes(client, project, research):
    template = choose(client, project)
    draft = research / "draf.docx"
    write(draft, ("Pendahuluan", "Heading 1"), ("Latar Belakang", "Heading 2"), BODY, ("Cerita Kami", "Heading 1"), ("Pembahasan", "Heading 1"), BODY)
    before = draft.read_bytes()
    result = check(client, project, "draf.docx")
    items = by_title(result)
    assert draft.read_bytes() == before
    assert items["Pembahasan"]["found"] and items["Penutup"]["found"] is None and not result["outdated"]
    assert result["note"]  # The AI was off, and the user is told.

    template["sections"].pop()
    client.put(url_of(project), json=template)
    assert wait(client, project)["check"]["outdated"]
    check(client, project, "draf.docx")
    os.utime(draft, (1, 1))
    assert wait(client, project)["check"]["outdated"]

    folder = project["folders"][0]["id"]
    client.delete(f"/api/projects/{project['id']}/folders/{folder}")
    assert wait(client, project)["check"] is None


def test_draft_without_headings_says_so(client, project, research):
    choose(client, project)
    write(research / "draf.docx", BODY, BODY)
    assert check(client, project, "draf.docx")["headings"] == 0


def test_import_from_example_waits_for_approval(client, project, research):
    choose(client, project)
    write(
        research / "contoh.docx",
        ("ABSTRAK", "Heading 1"), ("BAB I PENDAHULUAN", "Heading 1"), ("Latar Belakang", "Heading 2"), ("BAB II KAJIAN LAPANGAN", "Heading 1"),
    )
    body = {"folder_id": project["folders"][0]["id"], "path": "contoh.docx", "kind": "example"}
    assert client.post(f"{url_of(project)}/import", json=body).status_code == 202
    status = wait(client, project)
    assert status["template"]["name"] == "Makalah"
    found = [(s["title"], s["level"], s["numbered"]) for s in status["imported"]["sections"]]
    assert found == [("Abstrak", 1, False), ("Pendahuluan", 1, True), ("Latar Belakang", 2, True), ("Kajian lapangan", 1, True)]
    assert status["imported"]["sections"][2]["purpose"]  # Guidance comes from the library.
    assert client.post(f"{url_of(project)}/import/accept").status_code == 200
    status = wait(client, project)
    assert status["template"]["name"] == "contoh" and status["imported"] is None
    assert client.post(f"{url_of(project)}/import/accept").status_code == 404


GUIDELINE = [
    "Skripsi memuat BAB I PENDAHULUAN dan BAB II STUDI LAPANGAN.",
    "BAB I PENDAHULUAN",
    "1.1 Latar Belakang",
    "Latar belakang memuat alasan pemilihan topik penelitian.",
    "1.2 Rumusan Masalah",
    "BAB II STUDI LAPANGAN",
    "Hal aman Daftar Pustaka",
]


def test_guideline_import_keeps_only_what_the_guideline_says(client, project, research, monkeypatch):
    monkeypatch.setattr(ai, "status", lambda *_: "ready")

    def item(title, level, purpose=""):
        return {"title": title, "level": level, "purpose": purpose}

    said = [
        item("BAB I PENDAHULUAN", 2), item("Latar Belakang", 3, "Latar belakang memuat alasan pemilihan topik penelitian."),
        item("Studi Lapangan", 1, "Bab ini wajib berisi lima puluh halaman."), item("Analisis Pasar", 1), item("Pendahuluan", 1),
        item("Halaman Pengesahan", 1), item("Daftar Pustaka", 1),
    ]
    monkeypatch.setattr(ai, "ask_json", lambda *_, **__: {"sections": said})
    write(research / "pedoman.docx", *GUIDELINE)
    body = {"folder_id": project["folders"][0]["id"], "path": "pedoman.docx", "kind": "guideline"}
    assert client.post(f"{url_of(project)}/import", json=body).status_code == 202
    status = wait(client, project)
    assert status["error"] is None
    sections = status["imported"]["sections"]
    # "Analisis Pasar" is not in the text; "Rumusan Masalah" is, though the model missed it.
    assert [(s["title"], s["level"]) for s in sections] == [
        ("Pendahuluan", 1), ("Latar Belakang", 2), ("Rumusan Masalah", 2), ("Studi Lapangan", 1), ("Daftar Pustaka", 1),
    ]
    assert sections[1]["purpose"] == "Latar belakang memuat alasan pemilihan topik penelitian."
    assert sections[3]["purpose"] == ""  # An invented rule.


def test_guideline_needs_the_ai(client, project, research):
    write(research / "pedoman.docx", *GUIDELINE)
    body = {"folder_id": project["folders"][0]["id"], "path": "pedoman.docx", "kind": "guideline"}
    assert client.post(f"{url_of(project)}/import", json=body).status_code == 503


def test_suggestions_leave_out_what_is_there(client, project, monkeypatch):
    template = choose(client, project)
    monkeypatch.setattr(ai, "status", lambda *_: "ready")
    monkeypatch.setattr(ai, "ask_json", lambda *_, **__: {"titles": ["2.1 Sensor pH", "Latar Belakang", "sensor ph"]})
    assert client.post(f"{url_of(project)}/sections/5/suggestions").status_code == 400  # No title yet.
    client.put(url_of(project), json={**template, "title": "Kualitas Air"})
    assert client.post(f"{url_of(project)}/sections/5/suggestions").json() == ["Sensor pH"]
    assert client.post(f"{url_of(project)}/sections/99/suggestions").status_code == 404


def test_levels_never_skip(client, project):
    template = choose(client, project)
    template["sections"][0]["level"] = 3
    assert client.put(url_of(project), json=template).json()["sections"][0]["level"] == 1


@pytest.mark.parametrize("change", [{"sections": []}, {"numbering": "x"}, {"cover": None}])
def test_broken_templates_are_refused(client, project, change):
    assert client.put(url_of(project), json={**choose(client, project), **change}).status_code == 422


def test_only_allowed_files(client, project, research, tmp_path):
    choose(client, project)
    folder = project["folders"][0]["id"]
    write(research / "draf.docx", "x")
    write(research / "~$draf.docx", "x")
    assert client.get(f"{url_of(project)}/files").json() == [{"folder_id": folder, "path": "draf.docx"}]
    for path in ("../secret/private.txt", str(tmp_path / "secret" / "private.txt")):
        for action, more in (("check", {}), ("import", {"kind": "example"})):
            answer = client.post(f"{url_of(project)}/{action}", json={"folder_id": folder, "path": path, **more})
            assert answer.status_code == 403
    assert client.post(f"{url_of(project)}/check", json={"folder_id": 999, "path": "draf.docx"}).status_code == 404


def test_needs_a_template_first(client, project, research):
    write(research / "draf.docx", "x")
    body = {"folder_id": project["folders"][0]["id"], "path": "draf.docx"}
    assert client.post(f"{url_of(project)}/check", json=body).status_code == 404
    assert client.get(f"{url_of(project)}/docx").status_code == 404


def test_library_is_complete():
    for template in library().values():
        for item in template["sections"]:
            assert item["purpose"] and item["title"] and item["level"] in (1, 2, 3)
    with pytest.raises(AppError):
        template_agent._read(".", "catatan.txt")
