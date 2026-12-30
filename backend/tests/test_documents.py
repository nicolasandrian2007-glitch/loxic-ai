import datetime
import hashlib
import zipfile

import docx
import openpyxl
import pytest
from pypdf import PdfReader

from app import readers

from .samples import make_docx, make_pdf


@pytest.fixture
def read(client, research):
    """Open a file from the allowed `research` folder through the API."""
    project = client.post("/api/projects", json={"name": "Air", "doc_type": "skripsi"}).json()
    folder = client.post(f"/api/projects/{project['id']}/folders", json={"path": str(research)}).json()["folders"][0]
    url = f"/api/projects/{project['id']}/folders/{folder['id']}/document"
    return lambda path, **params: client.get(url, params={"path": path, **params})


def test_pdf_pages(read, research):
    make_pdf(research / "a.pdf", [f"Isi halaman {n}" for n in range(1, 13)], first_label=123)
    first = read("a.pdf").json()
    assert (first["count"], first["total"], first["previous"], first["next"]) == (10, 12, None, 10)
    assert first["blocks"][0]["text"] == "Isi halaman 1"
    assert (first["blocks"][0]["page"], first["blocks"][0]["page_label"]) == (1, "123")
    last = read("a.pdf", start=10).json()
    assert [block["page"] for block in last["blocks"]] == [11, 12]
    assert (last["previous"], last["next"]) == (0, None)


def test_google_docs_pdf_keeps_its_lines(read, research):
    lines = ["Air bersih sangat penting bagi", "kesehatan masyarakat di kota"]
    make_pdf(research / "gdocs.pdf", [lines])
    # The sample must show the fault, or this test proves nothing.
    assert PdfReader(research / "gdocs.pdf").pages[0].extract_text().startswith("Air\n \nbersih\n")
    assert read("gdocs.pdf").json()["blocks"][0]["text"].split("\n") == lines


def test_scanned_pdf_is_reported(read, research):
    make_pdf(research / "scan.pdf", ["", ""])
    make_pdf(research / "mixed.pdf", ["", "teks"])
    assert "pindaian" in read("scan.pdf").json()["notes"][0]
    assert read("mixed.pdf").json()["notes"] == []


def test_locked_pdf(read, research):
    make_pdf(research / "locked.pdf", ["rahasia"], user_password="abc")
    make_pdf(research / "journal.pdf", ["boleh dibaca"], user_password="", owner_password="abc")
    refused = read("locked.pdf")
    assert refused.status_code == 422 and "kata sandi" in refused.json()["detail"]
    assert read("journal.pdf").json()["blocks"][0]["text"] == "boleh dibaca"


def test_docx_keeps_citations_notes_equations_and_order(read, research):
    make_docx(research / "bab2.docx")
    blocks = read("bab2.docx").json()["blocks"]
    assert [(b["type"], b["text"], b["section"]) for b in blocks] == [
        ("text", "Sebelum bab.", None),
        ("heading", "BAB II Tinjauan Pustaka", "BAB II Tinjauan Pustaka"),
        ("text", "Air bersih penting (Sari, 2021)[catatan 1]", "BAB II Tinjauan Pustaka"),
        ("text", "Rumus: x^(2)(1)/(2)", "BAB II Tinjauan Pustaka"),
        ("table", None, "BAB II Tinjauan Pustaka"),
        ("heading", "Catatan kaki", "Catatan kaki"),
        ("text", "[catatan 1] Lihat WHO.", "Catatan kaki"),
    ]
    assert blocks[4]["rows"] == [["Gabungan", "", "Suhu"], ["", "7,1", "28"]]


def test_long_docx_is_split(read, research):
    document = docx.Document()
    for number in range(200):
        document.add_paragraph(f"Paragraf {number}")
    document.save(research / "long.docx")
    page = read("long.docx", start=150).json()
    assert (page["blocks"][0]["text"], page["count"], page["total"], page["next"]) == ("Paragraf 150", 50, 200, None)


@pytest.mark.parametrize(
    "data",
    [
        "Lokasi;pH;Suhu\nHulu;7,1;28,5\n".encode("utf-8-sig"),
        "Lokasi,pH,Suhu\nHulu,\"7,1\",\"28,5\"\n".encode(),
        "Lokasi\tpH\tSuhu\nHulu\t7,1\t28,5\n".encode("utf-16"),
    ],
)
def test_csv_formats(read, research, data):
    (research / "a.csv").write_bytes(data)
    assert read("a.csv").json()["blocks"][0]["rows"] == [["Lokasi", "pH", "Suhu"], ["Hulu", "7,1", "28,5"]]


def test_csv_details(read, research):
    (research / "headerless.csv").write_bytes(b"7,1;28,5\n6,9;27,0\n")
    (research / "excel.csv").write_bytes("Suhu (°C);x\n28;1\n".encode("cp1252"))
    (research / "empty.csv").write_bytes(b"")
    (research / "long.csv").write_text("a;b\n" * 250)
    assert read("headerless.csv").json()["blocks"][0]["rows"][0] == ["7,1", "28,5"]
    assert read("excel.csv").json()["blocks"][0]["rows"][0][0] == "Suhu (°C)"
    assert read("empty.csv").json()["blocks"] == []
    page = read("long.csv", start=200).json()
    assert (page["count"], page["total"], page["next"], page["blocks"][0]["first_row"]) == (50, 250, None, 201)


def test_xlsx(read, research):
    book = openpyxl.Workbook()
    book.active.title = "Data"
    book.active.append(["Tanggal", "pH", "Rata-rata", None])
    book.active.append([datetime.datetime(2026, 1, 5), 7.1, "=AVERAGE(B2:B2)", True])
    second = book.create_sheet("Panjang")
    for number in range(150):
        second.append([number])
    book.save(research / "a.xlsx")

    data = read("a.xlsx").json()
    assert data["sheets"] == ["Data", "Panjang"]
    # openpyxl never calculates formulas, so this one has no result to show.
    assert data["blocks"][0]["rows"][1] == ["2026-01-05", "7.1", "=AVERAGE(B2:B2)", "TRUE"]
    assert "rumus" in data["notes"][0]
    assert read("a.xlsx", sheet=1).json()["next"] == 100
    page = read("a.xlsx", sheet=1, start=100).json()
    assert (page["blocks"][0]["rows"][0], page["count"], page["next"]) == (["100"], 50, None)
    assert read("a.xlsx", sheet=9).status_code == 404


@pytest.mark.parametrize("name", ["a.pdf", "a.docx", "a.xlsx"])
@pytest.mark.parametrize("data", [b"", b"bukan dokumen", b"\xd0\xcf\x11\xe0 old office"])
def test_broken_files_are_refused_clearly(read, research, name, data):
    (research / name).write_bytes(data)
    answer = read(name)
    assert answer.status_code == 422
    assert answer.json()["detail"].startswith(("File", "PDF"))


def test_zip_bomb_is_refused(read, research):
    with zipfile.ZipFile(research / "bomb.docx", "w", zipfile.ZIP_DEFLATED) as archive:
        with archive.open("word/document.xml", "w", force_zip64=True) as member:
            for _ in range(501):
                member.write(bytes(1024**2))
    assert read("bomb.docx").status_code == 413


def test_stuck_file_is_stopped(read, research, monkeypatch):
    make_pdf(research / "slow.pdf", ["x"])
    monkeypatch.setattr(readers, "TIMEOUT_SECONDS", 0.01)
    assert "terlalu lama" in read("slow.pdf").json()["detail"]


def test_only_supported_files_inside_the_folder(read, research, tmp_path):
    make_pdf(tmp_path / "secret" / "private.pdf", ["rahasia"])
    assert read("../secret/private.pdf").status_code == 403
    assert read(str(tmp_path / "secret" / "private.pdf")).status_code == 403
    assert read("missing.pdf").status_code == 404
    assert read("jurnal").status_code == 400
    (research / "a.exe").write_bytes(b"MZ")
    assert read("a.exe").status_code == 415


def test_reading_never_changes_the_file(read, research):
    make_docx(research / "a.docx")
    make_pdf(research / "a.pdf", ["x"])
    before = {p.name: (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns) for p in research.glob("a.*")}
    assert read("a.docx").status_code == read("a.pdf").status_code == 200
    after = {p.name: (hashlib.sha256(p.read_bytes()).digest(), p.stat().st_mtime_ns) for p in research.glob("a.*")}
    assert before == after
