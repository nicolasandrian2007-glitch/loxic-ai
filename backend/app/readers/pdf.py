import re
from pathlib import Path

from pypdf import PdfReader

from ..errors import AppError
from .common import clean, result

PAGES = 10


def _page_text(page) -> str:
    # pypdf's "layout" mode is not used: it mixes the columns of journal articles.
    text = page.extract_text()
    lines = text.split("\n")
    if sum(line == " " for line in lines) > len(lines) / 5:
        return _rebuild_lines(page)
    return text


def _rebuild_lines(page) -> str:
    """Google Docs PDFs place every word separately, which pypdf reads as one word per
    line. Put words that share a baseline back on the same line."""
    parts: list[str] = []
    last = None  # Position and estimated right edge of the previous word.

    def visit(text, outer, inner, _font, size):
        nonlocal last
        text = text.strip("\n")
        if not text:
            return
        x = inner[4] * outer[0] + inner[5] * outer[2] + outer[4]
        y = inner[4] * outer[1] + inner[5] * outer[3] + outer[5]
        size = abs(size * outer[0]) or 1
        if last is not None:
            last_y, reach = last
            if abs(y - last_y) > size / 2:
                parts.append("\n")
            elif x > reach:  # A clear gap, such as the next table cell.
                parts.append(" ")
        parts.append(text)
        last = y, x + size * (0.75 * len(text) + 1)

    page.extract_text(visitor_text=visit)
    # pypdf sometimes adds a space of its own next to the real one.
    lines = re.sub(" {2,}", " ", "".join(parts)).split("\n")
    return "\n".join(line.strip() for line in lines)


def read_pdf(path: Path, start: int, size: int = PAGES) -> dict:
    reader = PdfReader(path)
    # Many journals set only an owner password: anyone may open the file, so "" works.
    if reader.is_encrypted and not reader.decrypt(""):
        raise AppError(422, "PDF ini dikunci kata sandi. Simpan salinan tanpa kata sandi, lalu buka salinannya.")
    total = len(reader.pages)
    try:
        labels = reader.page_labels
    except Exception:  # Broken labels are common and should not hide the text.
        labels = []

    blocks, empty, failed = [], 0, []
    for index in range(start, min(start + size, total)):
        number = index + 1
        try:
            text = clean(_page_text(reader.pages[index])).strip()
        except Exception:  # One bad page should not hide the others.
            text = ""
            failed.append(number)
        else:
            empty += not text
        label = labels[index] if index < len(labels) else str(number)
        blocks.append(
            {
                "type": "page",
                "text": text,
                "page": number,
                # The number printed on the page, e.g. 123 for the first page of a journal article.
                "page_label": label if label != str(number) else None,
            }
        )

    notes = []
    if failed:
        notes.append(f"Halaman yang gagal dibaca: {', '.join(map(str, failed))}.")
    if blocks and empty == len(blocks):
        notes.append(
            "Halaman-halaman ini tidak berisi teks. Kemungkinan hasil pindaian (scan), "
            "yang belum bisa dibaca LOXIC.AI."
        )
    return result("pdf", blocks, start, len(blocks), size, total=total, more=start + size < total, notes=notes)
