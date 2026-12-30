import re
import zipfile
from pathlib import Path

from ..errors import AppError

MAX_UNPACKED_BYTES = 500 * 1024**2
# Guidance in the documents that word_export.py makes. It is not the student's own text.
GUIDE_STYLE = "Panduan LOXIC"
OLD_OFFICE_OR_ENCRYPTED = b"\xd0\xcf\x11\xe0"

# Control characters and lone surrogates cannot be shown, and the latter break JSON.
_UNUSABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
# PDFs often store "fi" as one glyph, which would make "definisi" unsearchable. Full
# Unicode normalisation is avoided on purpose: it would turn "m²" into "m2".
_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})


def clean(text: str) -> str:
    return _UNUSABLE.sub("", text).translate(_LIGATURES)


def result(kind: str, blocks: list[dict], start: int, count: int, step: int, *,
           total: int | None, more: bool, notes: list[str] | None = None,
           sheets: list[str] | None = None) -> dict:
    """One screenful: items `start` to `start + count` of pages, paragraphs or rows."""
    return {
        "kind": kind,
        "blocks": blocks,
        "start": start,
        "count": count,
        "total": total,
        "previous": max(0, start - step) if start > 0 else None,
        "next": start + step if more else None,
        "sheets": sheets or [],
        "notes": notes or [],
    }


def check_office_file(path: Path) -> None:
    """DOCX and XLSX are zip files. Refuse locked ones and ones that unpack enormously."""
    with path.open("rb") as file:
        if file.read(4) == OLD_OFFICE_OR_ENCRYPTED:
            raise AppError(
                422,
                "File ini dikunci kata sandi atau memakai format Office lama. "
                "Buka di Word atau Excel, lalu simpan ulang tanpa kata sandi.",
            )
    with zipfile.ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise AppError(413, "Isi file terlalu besar untuk dibuka.")
