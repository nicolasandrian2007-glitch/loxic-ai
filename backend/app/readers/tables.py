import csv
import datetime
from itertools import islice
from pathlib import Path

import openpyxl

from ..errors import AppError
from .common import check_office_file, clean, result

ROWS = 100
COLUMNS = 100
TOO_WIDE = f"Hanya {COLUMNS} kolom pertama yang ditampilkan."


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # What Excel on Windows writes when you choose plain "CSV".
        return data.decode("cp1252", errors="replace")


def _delimiter(lines: list[str]) -> str:
    # ";" goes first: Indonesian Excel uses it, because "," is the decimal sign there.
    # In "7,1;28,5" the comma also splits evenly, so trying "," first would be wrong.
    candidates = ";\t|,"
    for delimiter in candidates:
        widths = {len(row) for row in csv.reader(lines, delimiter=delimiter) if row}
        if len(widths) == 1 and widths.pop() > 1:
            return delimiter
    first = lines[0] if lines else ""
    return max(candidates, key=first.count) if any(d in first for d in candidates) else ","


def read_csv(path: Path, start: int, size: int = ROWS) -> dict:
    csv.field_size_limit(10 * 1024**2)
    lines = _decode(path.read_bytes()).splitlines(keepends=True)
    rows = list(csv.reader(lines, delimiter=_delimiter(lines[:20])))
    shown = [[clean(cell) for cell in row] for row in rows[start : start + size]]
    notes = [TOO_WIDE] if any(len(row) > COLUMNS for row in shown) else []
    blocks = [{"type": "table", "rows": [row[:COLUMNS] for row in shown], "first_row": start + 1}] if shown else []
    return result(
        "csv", blocks, start, len(shown), size, total=len(rows), more=start + size < len(rows), notes=notes
    )


def _show(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime.datetime):
        return value.date().isoformat() if value.time() == datetime.time() else value.isoformat(" ")
    return clean(str(value))


def _rows(path: Path, sheet: int, start: int, size: int, *, values: bool) -> tuple[list[str], list[tuple]]:
    book = openpyxl.load_workbook(path, read_only=True, data_only=values, keep_links=False)
    try:
        sheets = book.worksheets
        if sheet >= len(sheets):
            raise AppError(404, "Lembar kerja tidak ditemukan.")
        # Some programs save a wrong table size, which would silently cut off rows.
        sheets[sheet].reset_dimensions()
        # One extra row tells whether there is a next screen.
        rows = list(islice(sheets[sheet].iter_rows(values_only=True), start, start + size + 1))
        return [clean(item.title) for item in sheets], rows
    finally:
        book.close()


def read_xlsx(path: Path, start: int, sheet: int, size: int = ROWS) -> dict:
    check_office_file(path)
    names, values = _rows(path, sheet, start, size, values=True)
    _, formulas = _rows(path, sheet, start, size, values=False)
    uncalculated = False
    shown = []
    for value_row, formula_row in zip(values[:size], formulas[:size]):
        cells = []
        for value, formula in zip(value_row[:COLUMNS], formula_row[:COLUMNS]):
            # Without this, a formula Excel never calculated would look like an empty cell.
            if value is None and formula is not None:
                uncalculated = True
                value = formula if isinstance(formula, str) else "(rumus)"
            cells.append(_show(value))
        shown.append(cells)

    notes = [TOO_WIDE] if any(len(row) > COLUMNS for row in values[:size]) else []
    if uncalculated:
        notes.append(
            "Sebagian rumus belum punya hasil, jadi yang tampil adalah rumusnya. "
            "Buka dan simpan file di Excel agar hasilnya terbaca."
        )
    blocks = [{"type": "table", "rows": shown, "first_row": start + 1}] if any(map(any, shown)) else []
    return result(
        "xlsx", blocks, start, len(shown), size, total=None, more=len(values) > size, notes=notes, sheets=names
    )
