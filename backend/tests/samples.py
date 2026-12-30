"""Builds small real documents for the tests."""

import docx
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

MATH = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'


def _line(text, x, y):
    return f"BT /F1 12 Tf {x} {y} Td ({text}) Tj ET"


def _word_by_word(lines):
    """Text sits in a flipped coordinate system, as in real Google Docs exports."""
    drawn = []
    for row, line in enumerate(lines):
        x = 0
        for word in line.replace(" ", "| |").split("|"):
            drawn.append(f"BT /F1 16 Tf 1 0 0 -1 0 .68 Tm {x} {-14 - row * 20} Td ({word}) Tj ET")
            x += 8 * len(word)
    return "1 0 0 -1 0 842 cm .75 0 0 .75 72 72 cm " + " ".join(drawn)


def make_pdf(path, pages, *, first_label=None, user_password=None, owner_password=None):
    """Each item in `pages` is a page's text; "" makes a page without text, like a scan.
    A list of lines is written the way Google Docs does it: every word placed separately."""
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for text in pages:
        page = writer.add_blank_page(width=595, height=842)
        if text:
            content = DecodedStreamObject()
            content.set_data((_word_by_word(text) if isinstance(text, list) else _line(text, 72, 720)).encode("latin-1"))
            page[NameObject("/Contents")] = writer._add_object(content)
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
    if first_label:
        writer.set_page_label(0, len(pages) - 1, "/D", start=first_label)
    if user_password is not None:
        writer.encrypt(user_password, owner_password, algorithm="AES-256")
    writer.write(path)
    assert len(PdfReader(path).pages) == len(pages) if not user_password else True


def make_docx(path):
    document = docx.Document()
    document.add_paragraph("Sebelum bab.")
    document.add_heading("BAB II Tinjauan Pustaka", level=1)
    paragraph = document.add_paragraph("Air bersih penting")
    # How Mendeley Cite stores a citation.
    paragraph._p.append(
        parse_xml(f"<w:sdt {nsdecls('w')}><w:sdtContent><w:r><w:t> (Sari, 2021)</w:t></w:r></w:sdtContent></w:sdt>")
    )
    paragraph._p.append(
        parse_xml(f'<w:del {nsdecls("w")} w:id="9" w:author="a"><w:r><w:delText>dihapus</w:delText></w:r></w:del>')
    )
    paragraph._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:footnoteReference w:id="7"/></w:r>'))
    equation = document.add_paragraph("Rumus: ")
    equation._p.append(
        parse_xml(
            f"<m:oMath {MATH}><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup>"
            "<m:f><m:num><m:r><m:t>1</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>"
        )
    )
    table = document.add_table(rows=2, cols=3)
    for index, text in enumerate(["Lokasi", "pH", "Suhu", "", "7,1", "28"]):
        table.cell(index // 3, index % 3).text = text
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Gabungan"
    notes = (
        f'<w:footnotes {nsdecls("w")}><w:footnote w:id="7"><w:p><w:r><w:footnoteRef/></w:r>'
        "<w:r><w:t>Lihat WHO.</w:t></w:r></w:p></w:footnote></w:footnotes>"
    )
    part = Part(
        PackURI("/word/footnotes.xml"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
        notes.encode(),
        document.part.package,
    )
    document.part.relate_to(part, RELATIONSHIP_TYPE.FOOTNOTES)
    document.save(path)
