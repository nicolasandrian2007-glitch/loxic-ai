import json
import sys
from pathlib import Path

from ..errors import AppError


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


def main() -> None:
    try:
        answer = read(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    except AppError as error:
        answer = {"error": [error.status, error.message]}
    except PermissionError:
        answer = {"error": [403, "Windows tidak mengizinkan file ini dibuka. Mungkin sedang dipakai program lain."]}
    # json keeps the output plain ASCII, so any text survives the pipe.
    print(json.dumps(answer))


main()
