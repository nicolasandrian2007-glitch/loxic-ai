"""DOCX text in reading order.

python-docx's own `paragraph.text` skips content controls, where Mendeley and Word put
citations, as well as footnotes and equations. So the XML is walked here instead.
"""

from collections.abc import Iterator
from pathlib import Path

import docx
from docx.oxml import parse_xml
from docx.oxml.ns import qn

from .common import GUIDE_STYLE, check_office_file, clean, result

BLOCKS = 150
MATH = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
# Tracked deletions, formatting, and the duplicate copy Word keeps of each text box.
SKIPPED = {qn("w:del"), qn("w:moveFrom"), qn("w:pPr"), qn("w:rPr"), qn("w:tblPr"), qn("w:sdtPr"), FALLBACK}
SYMBOLS = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n", qn("w:noBreakHyphen"): "-"}
NOTE_MARKS = {qn("w:footnoteReference"): "footnotes", qn("w:endnoteReference"): "endnotes"}


class _Reader:
    def __init__(self, path: Path):
        self.document = docx.Document(str(path))
        self.styles = {style.style_id: style for style in self.document.styles}
        self.note_order: list[tuple[str, str]] = []

    def text(self, element) -> str:
        tag = element.tag
        if tag in SKIPPED or not isinstance(tag, str):
            return ""
        if tag in (qn("w:t"), MATH + "t"):
            return element.text or ""
        if tag in SYMBOLS:
            return SYMBOLS[tag]
        if tag in NOTE_MARKS:
            self.note_order.append((NOTE_MARKS[tag], element.get(qn("w:id"))))
            return f"[catatan {len(self.note_order)}]"
        # Without these, one half would read as "12" and x squared as "x2".
        if tag == MATH + "f":
            return f"({self.part(element, 'num')})/({self.part(element, 'den')})"
        if tag == MATH + "sSup":
            return f"{self.part(element, 'e')}^({self.part(element, 'sup')})"
        if tag == MATH + "sSub":
            return f"{self.part(element, 'e')}_({self.part(element, 'sub')})"
        inner = "".join(self.text(child) for child in element)
        # Paragraphs found this way sit inside a text box, table cell or note.
        return f"{inner}\n" if tag == qn("w:p") else inner

    def part(self, element, name: str) -> str:
        found = element.find(MATH + name)
        return "" if found is None else self.text(found)

    def style_name(self, paragraph) -> str:
        style = self.styles.get(paragraph.style)
        return "" if style is None else (style.name or "").lower()

    def heading_level(self, paragraph) -> int | None:
        style = self.styles.get(paragraph.style)
        seen = set()
        while style is not None and style.style_id not in seen:
            seen.add(style.style_id)
            name = (style.name or "").lower()
            if name == "title":
                return 1
            if name.startswith("heading ") and name[8:].isdigit():
                return int(name[8:])
            style = style.base_style
        return None

    def rows(self, table) -> list[list[str]]:
        rows = []
        for row in _children(table, qn("w:tr")):
            cells = []
            for cell in _children(row, qn("w:tc")):
                cells.append(clean(self.text(cell)).strip())
                span = cell.find(f"{qn('w:tcPr')}/{qn('w:gridSpan')}")
                if span is not None:  # Keep later columns lined up after a merged cell.
                    cells.extend([""] * min(int(span.get(qn("w:val"), 1)) - 1, 100))
            rows.append(cells)
        return rows

    def blocks(self) -> Iterator[dict]:
        for element in _children(self.document.element.body, qn("w:p"), qn("w:tbl")):
            if element.tag == qn("w:tbl"):
                if rows := self.rows(element):
                    yield {"type": "table", "rows": rows}
            elif text := clean(self.text(element)).strip():
                if level := self.heading_level(element):
                    yield {"type": "heading", "text": text, "level": level}
                    continue
                block = {"type": "text", "text": text}
                name = self.style_name(element)
                if name == GUIDE_STYLE.lower():
                    block["guide"] = True
                elif name.startswith("toc "):
                    block["contents"] = True  # A line of the table of contents.
                yield block
        yield from self.notes()

    def notes(self) -> Iterator[dict]:
        marks = list(self.note_order)
        if not marks:
            return
        found = {}
        for relation in self.document.part.rels.values():
            kind = relation.reltype.rsplit("/", 1)[-1]
            if kind in NOTE_MARKS.values() and not relation.is_external:
                for note in parse_xml(relation.target_part.blob):
                    if isinstance(note.tag, str):
                        found[kind, note.get(qn("w:id"))] = clean(self.text(note)).strip()
        yield {"type": "heading", "text": "Catatan kaki", "level": 2}
        for number, mark in enumerate(marks, start=1):
            yield {"type": "text", "text": f"[catatan {number}] {found.get(mark, '(tidak ditemukan)')}"}


def _children(parent, *wanted: str) -> Iterator:
    """Direct children, looking through wrappers such as content controls."""
    for child in parent:
        if child.tag in wanted:
            yield child
        elif child.tag in (qn("w:sdt"), qn("w:sdtContent"), qn("w:ins"), qn("w:moveTo"), qn("w:customXml")):
            yield from _children(child, *wanted)


def read_docx(path: Path, start: int, size: int = BLOCKS) -> dict:
    check_office_file(path)
    section = None
    blocks = []
    for block in _Reader(path).blocks():
        if block["type"] == "heading":
            section = block["text"]
        # A DOCX stores no page numbers, so the heading is the place to cite.
        blocks.append({**block, "section": section})
    shown = blocks[start : start + size]
    return result(
        "docx", shown, start, len(shown), size, total=len(blocks), more=start + size < len(blocks)
    )
