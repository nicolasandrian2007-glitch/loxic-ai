import json
import sys
from pathlib import Path

from ..errors import AppError


EVERYTHING = 10**9
# Rows of numbers have little meaning to search for; the first ones show what a table is about.
TABLE_ROWS = 300


def read(path: Path, start: int, sheet: int) -> dict:
    # Imported here so that opening a CSV does not wait for the PDF library.
    match path.suffix.lower():
        case ".pdf":
            from .pdf import read_pdf

            return read_pdf(path, start)
        case ".docx":
            from .word import read_docx

            return read_docx(path, start)
        case ".csv":
            from .tables import read_csv

            return read_csv(path, start)
        case ".xlsx":
            from .tables import read_xlsx

            return read_xlsx(path, start, sheet)
    raise ValueError(path.suffix)


def read_whole(path: Path) -> dict:
    """The full text for the search index, except that tables stop after TABLE_ROWS rows."""
    match path.suffix.lower():
        case ".pdf":
            from .pdf import read_pdf

            return {"parts": [read_pdf(path, 0, size=EVERYTHING)]}
        case ".docx":
            from .word import read_docx

            return {"parts": [read_docx(path, 0, size=EVERYTHING)]}
        case ".csv":
            from .tables import read_csv

            return {"parts": [read_csv(path, 0, size=TABLE_ROWS)]}
        case ".xlsx":
            from .tables import read_xlsx

            first = read_xlsx(path, 0, 0, size=TABLE_ROWS)
            others = [read_xlsx(path, 0, sheet, size=TABLE_ROWS) for sheet in range(1, len(first["sheets"]))]
            return {"parts": [first, *others]}
    raise ValueError(path.suffix)


def main() -> None:
    path = Path(sys.argv[1])
    try:
        answer = read_whole(path) if sys.argv[2] == "whole" else read(path, int(sys.argv[2]), int(sys.argv[3]))
    except AppError as error:
        answer = {"error": [error.status, error.message]}
    except PermissionError:
        answer = {"error": [403, "Windows tidak mengizinkan file ini dibuka. Mungkin sedang dipakai program lain."]}
    # json keeps the output plain ASCII, so any text survives the pipe.
    print(json.dumps(answer))


main()
