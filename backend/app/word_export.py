"""Build a Word document from a template: real heading styles, automatic chapter numbers,
a table of contents and page numbers. A template gives its titles and, if wanted, its guidance
in a separate style that is easy to remove. A draft chapter also gives its text, in which
every sentence that still needs a look is marked yellow."""

import io
from collections.abc import Callable

import docx
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from .outline import normalise
from .readers.common import GUIDE_STYLE

NUMBERS = {
    "bab": [("upperRoman", "BAB %1"), ("decimal", "%1.%2"), ("decimal", "%1.%2.%3")],
    "angka": [("decimal", "%1."), ("decimal", "%1.%2"), ("decimal", "%1.%2.%3")],
}
NUMBERING_ID = 77


def build_draft(template: dict, number: int | None, sections: list[dict], references: list[str]) -> bytes:
    """One chapter. A section has a title, level, numbered, note, and paragraphs of
    (text, doubt) pairs; doubt says what the user still has to look at, or is ""."""
    listed = {"title": "Daftar Pustaka", "level": 1, "numbered": False}
    titles = [{**listed, **section} for section in [*sections, listed]]
    shown = {**template, "title": "", "cover": False, "sections": titles}
    return build(shown, guide=False, start=number or 1, text=lambda document, section: _text(document, section, references))


def _text(document, section: dict, references: list[str]) -> None:
    if "note" not in section:  # The reference list.
        for entry in references:
            paragraph = document.add_paragraph(entry)
            paragraph.paragraph_format.left_indent = Cm(1)
            paragraph.paragraph_format.first_line_indent = Cm(-1)
            paragraph.paragraph_format.space_after = Pt(6)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        return
    if section["note"]:
        document.add_paragraph(section["note"], style=GUIDE_STYLE)
    for sentences in section["paragraphs"]:
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.first_line_indent = Cm(1.25)
        for number, (text, doubt) in enumerate(sentences):
            run = paragraph.add_run(f"{' ' if number else ''}{text}")
            if doubt:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
                paragraph.add_run(f" [{doubt}]").font.highlight_color = WD_COLOR_INDEX.YELLOW


def build(template: dict, guide: bool, start: int = 1, text: Callable | None = None) -> bytes:
    document = docx.Document()
    document.core_properties.author = ""
    document.core_properties.comments = ""
    document.core_properties.title = template["title"]
    _styles(document, template)
    numbered = template["numbering"] in NUMBERS
    if numbered:
        _numbering(document, template["numbering"], start)
    _page(document.sections[0], template["format"])

    if template["cover"]:
        _cover(document, template)
    elif template["title"]:
        document.add_paragraph(template["title"], style="Title")

    sections = template["sections"]
    # With a cover, pages before the first numbered chapter count i, ii, iii and the text
    # starts at 1. Without one the document is short and simply runs on.
    split = next((n for n, s in enumerate(sections) if s["level"] == 1 and s["numbered"]), 0) if numbered else 0
    first = document.sections[0]
    first.different_first_page_header_footer = template["cover"]
    _page_number(first)
    if template["cover"]:
        _number_format(first, "lowerRoman")

    fresh = False  # Whether we are already at the top of a page.
    for position, section in enumerate(sections):
        if position == split and template["cover"]:
            body = document.add_section(WD_SECTION.NEW_PAGE)
            body.different_first_page_header_footer = False
            _number_format(body, "decimal", start=1)
            fresh = True
        heading = document.add_heading(level=section["level"])
        chapter = section["level"] == 1
        if chapter and template["cover"] and not fresh:
            heading.paragraph_format.page_break_before = True
        fresh = False
        if numbered and not section["numbered"]:
            _without_number(heading)
        elif chapter and template["numbering"] == "bab":
            heading.add_run().add_break()  # "BAB I" stands on a line of its own.
        heading.add_run(section["title"])
        if text:
            text(document, section)
            continue
        if normalise(section["title"]) == "daftar isi":
            _contents(document, sections, template["numbering"])
            continue
        if guide:
            _guidance(document, section)
        document.add_paragraph()
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _styles(document, template: dict) -> None:
    form = template["format"]
    styles = document.styles
    normal = styles["Normal"]
    _font(normal, form["font"], form["size"])
    language = OxmlElement("w:lang")
    language.set(qn("w:val"), "id-ID")
    normal.element.get_or_add_rPr().append(language)
    normal.paragraph_format.line_spacing = form["spacing"]
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    chapters = template["numbering"] == "bab"
    for level in (1, 2, 3):
        style = styles[f"Heading {level}"]
        _font(style, form["font"], form["size"] + 2 if level == 1 else form["size"], bold=True)
        style.paragraph_format.space_before = Pt(0 if level == 1 and chapters else 12)
        style.paragraph_format.space_after = Pt(12 if level == 1 else 6)
        style.paragraph_format.alignment = (
            WD_ALIGN_PARAGRAPH.CENTER if level == 1 and chapters else WD_ALIGN_PARAGRAPH.LEFT
        )
        style.font.all_caps = level == 1 and chapters
    title = styles["Title"]
    _font(title, form["font"], 14, bold=True)
    title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(12)
    if (border := title.element.pPr.find(qn("w:pBdr"))) is not None:
        title.element.pPr.remove(border)
    for level in (1, 2, 3):
        entry = styles.add_style(f"toc {level}", WD_STYLE_TYPE.PARAGRAPH)
        entry.base_style = normal
        entry.paragraph_format.left_indent = Cm(0.75 * (level - 1))
        entry.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    note = styles.add_style(GUIDE_STYLE, WD_STYLE_TYPE.PARAGRAPH)
    note.base_style = normal
    note.font.italic = True
    note.font.size = Pt(10)
    note.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    note.paragraph_format.line_spacing = 1
    note.paragraph_format.space_after = Pt(3)
    note.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT


def _font(style, name: str, size: float, bold: bool = False) -> None:
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.rPr.rFonts
    for attribute in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        fonts.attrib.pop(qn(f"w:{attribute}"), None)
    fonts.set(qn("w:eastAsia"), name)
    fonts.set(qn("w:cs"), name)


def _numbering(document, kind: str, start: int) -> None:
    """Tie the numbers to the heading styles, so new headings number themselves."""
    levels = ""
    for level, (number, text) in enumerate(NUMBERS[kind]):
        alone = kind == "bab" and level == 0
        levels += (
            f'<w:lvl w:ilvl="{level}"><w:start w:val="{1 if level else start}"/><w:numFmt w:val="{number}"/>'
            f'<w:pStyle w:val="Heading{level + 1}"/>'
            # Without isLgl, subsections of BAB II would be numbered "II.1".
            + ("<w:isLgl/>" if level else "")
            + f'<w:suff w:val="{"nothing" if alone else "space"}"/><w:lvlText w:val="{text}"/>'
            '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="0" w:firstLine="0"/></w:pPr></w:lvl>'
        )
    numbering = document.part.numbering_part.element
    abstract = parse_xml(
        f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{NUMBERING_ID}">'
        f'<w:multiLevelType w:val="multilevel"/>{levels}</w:abstractNum>'
    )
    # Word requires every abstractNum to come before the first num.
    numbering.insert(0, abstract)
    numbering.append(
        parse_xml(
            f'<w:num {nsdecls("w")} w:numId="{NUMBERING_ID}"><w:abstractNumId w:val="{NUMBERING_ID}"/></w:num>'
        )
    )
    for level in range(3):
        properties = document.styles[f"Heading {level + 1}"].element.get_or_add_pPr()
        chosen = properties.get_or_add_numPr()
        chosen.get_or_add_ilvl().val = level
        chosen.get_or_add_numId().val = NUMBERING_ID


def _without_number(paragraph) -> None:
    paragraph._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = 0


def _page(section, form: dict) -> None:
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin, section.bottom_margin = Cm(form["top"]), Cm(form["bottom"])
    section.left_margin, section.right_margin = Cm(form["left"]), Cm(form["right"])
    section.header_distance = section.footer_distance = Cm(min(1.5, form["bottom"]))


def _cover(document, template: dict) -> None:
    lines = [template["title"] or "[JUDUL DOKUMEN]", "", template["name"].upper(), "", "", "Disusun oleh:",
             "[Nama lengkap]", "[NIM]", "", "", "[PROGRAM STUDI]", "[FAKULTAS]", "[UNIVERSITAS]", "[TAHUN]"]
    for number, line in enumerate(lines):
        paragraph = document.add_paragraph(line, style="Title" if number == 0 else "Normal")
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _guidance(document, section: dict) -> None:
    def add(label: str, text: str) -> None:
        paragraph = document.add_paragraph(style=GUIDE_STYLE)
        if label:
            paragraph.add_run(label).bold = True
        paragraph.add_run(text)

    if section["purpose"]:
        add("Tujuan bagian ini: ", section["purpose"])
    if section["contents"]:
        add("Yang perlu ada:", "")
        for item in section["contents"]:
            add("", f"- {item}")
    if section["example"]:
        add("Contoh: ", section["example"])


def _field(paragraph, code: str, shown: str | None = None) -> None:
    """A Word field. Without `shown` the end mark is left to the caller."""
    for kind in ("begin", "separate"):
        run = paragraph.add_run()
        mark = OxmlElement("w:fldChar")
        mark.set(qn("w:fldCharType"), kind)
        run._r.append(mark)
        if kind == "begin":
            instruction = OxmlElement("w:instrText")
            instruction.set(qn("xml:space"), "preserve")
            instruction.text = code
            paragraph.add_run()._r.append(instruction)
    if shown is not None:
        paragraph.add_run(shown)
        _end_field(paragraph)


def _end_field(paragraph) -> None:
    mark = OxmlElement("w:fldChar")
    mark.set(qn("w:fldCharType"), "end")
    paragraph.add_run()._r.append(mark)


def _contents(document, sections: list[dict], numbering: str) -> None:
    """A real table of contents, already filled with the titles. Word adds the page numbers
    when the user updates it."""
    counts = [0, 0, 0]
    entries = []
    for section in sections:
        level = section["level"]
        number = ""
        if numbering in NUMBERS and section["numbered"]:
            counts[level - 1] += 1
            counts[level:] = [0] * (3 - level)
            if level > 1:
                number = ".".join(map(str, counts[:level])) + " "
            else:
                number = f"BAB {_roman(counts[0])} " if numbering == "bab" else f"{counts[0]}. "
        if normalise(section["title"]) != "daftar isi":
            entries.append((level, number + section["title"]))
    paragraph = None
    for level, text in entries:
        first = paragraph is None
        paragraph = document.add_paragraph(style=f"toc {level}")
        if first:
            _field(paragraph, ' TOC \\o "1-3" \\h \\z \\u ')
        paragraph.add_run(text)
    if paragraph is not None:
        _end_field(paragraph)


def _roman(number: int) -> str:
    text = ""
    for value, sign in ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while number >= value:
            text, number = text + sign, number - value
    return text


def _page_number(section) -> None:
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _field(paragraph, " PAGE ", "1")


def _number_format(section, kind: str, start: int | None = None) -> None:
    number = section._sectPr.find(qn("w:pgNumType"))
    if number is None:
        number = OxmlElement("w:pgNumType")
        section._sectPr.insert_element_before(
            number, "w:cols", "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:textDirection", "w:bidi",
            "w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange",
        )
    number.set(qn("w:fmt"), kind)
    if start is not None:
        number.set(qn("w:start"), str(start))
