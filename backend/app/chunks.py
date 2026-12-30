"""Cut documents into passages that are small enough to search and cite.

A passage never crosses a page or a heading, so each one has exactly one place to cite.
"""

from collections.abc import Iterator

SIZE = 1200
OVERLAP = 150


def split_text(text: str) -> Iterator[str]:
    """Split long text at a line, sentence or word end. Pieces overlap a little, so a
    sentence on the edge is complete in at least one of them."""
    start = 0
    while len(text) - start > SIZE:
        window = text[start : start + SIZE]
        cut = SIZE
        for mark in ("\n", ". ", " "):
            found = window.rfind(mark, SIZE // 2)
            if found != -1:
                cut = found + len(mark)
                break
        yield text[start : start + cut].strip()
        start += cut - OVERLAP
        # Begin the next piece at a whole word.
        space = text.find(" ", start, start + OVERLAP)
        start = space + 1 if space != -1 else start
    if rest := text[start:].strip():
        yield rest


def _row_text(row: list[str]) -> str:
    return " | ".join(cell for cell in row if cell)


def make_passages(parts: list[dict]) -> list[dict]:
    """Passages as {"text": ..., "place": {...}}. `place.start` is where the viewer opens."""
    passages: list[dict] = []
    for sheet, part in enumerate(parts):
        match part["kind"]:
            case "pdf":
                passages += _pdf(part)
            case "docx":
                passages += _docx(part)
            case _:
                name = part["sheets"][sheet] if part["sheets"] else None
                passages += _table(part, sheet, name)
    return passages


def _pdf(part: dict) -> Iterator[dict]:
    for block in part["blocks"]:
        place = {"start": block["page"] - 1, "page": block["page"], "page_label": block["page_label"]}
        for text in split_text(block["text"]):
            yield {"text": text, "place": place}


def _docx(part: dict) -> Iterator[dict]:
    section, start, pending = None, 0, []

    def flush() -> Iterator[dict]:
        for text in split_text("\n".join(pending)):
            yield {"text": text, "place": {"start": start, "section": section}}

    for number, block in enumerate(part["blocks"]):
        if block.get("guide"):
            continue  # Its examples must never be found as if they were the student's data.
        if block["type"] == "table":
            text = "\n".join(filter(None, map(_row_text, block["rows"])))
        else:
            text = block["text"]
        full = sum(map(len, pending)) + len(text) > SIZE
        if pending and (block["type"] == "heading" or full):
            yield from flush()
            pending = []
        if not pending:
            start, section = number, block["section"]
        pending.append(text)
    if pending:
        yield from flush()


def _table(part: dict, sheet: int, name: str | None) -> Iterator[dict]:
    for block in part["blocks"]:
        header = _row_text(block["rows"][0])
        lines: list[str] = []
        first = 1
        for number, row in enumerate(block["rows"], start=1):
            line = _row_text(row)[:SIZE]
            if lines and sum(map(len, lines)) + len(line) > SIZE:
                yield _table_passage(lines, first, sheet, name)
                # Repeat the header, or a passage would be numbers without a meaning.
                lines, first = [header[:SIZE]], number
            if line:
                lines.append(line)
        if lines:
            yield _table_passage(lines, first, sheet, name)


def _table_passage(lines: list[str], first: int, sheet: int, name: str | None) -> dict:
    return {"text": "\n".join(lines), "place": {"start": first - 1, "first_row": first, "sheet": sheet, "sheet_name": name}}
