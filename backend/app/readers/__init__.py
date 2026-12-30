"""Read PDF, DOCX, CSV and XLSX files without ever changing them.

Documents come from the internet and may be broken or hostile, so each read runs in
its own process (see __main__.py). A stuck file is stopped instead of freezing the app.
"""

import json
import subprocess
import sys
from pathlib import Path

from ..errors import AppError

EXTENSIONS = {".pdf", ".docx", ".csv", ".xlsx"}
MAX_BYTES = 200 * 1024**2
TIMEOUT_SECONDS = 60


def is_readable(name: str) -> bool:
    return Path(name).suffix.lower() in EXTENSIONS


def read_document(path: Path, start: int = 0, sheet: int = 0) -> dict:
    """Read one screenful of `path`, which must already have passed the sandbox."""
    if not path.is_file():
        raise AppError(400, "Yang dibuka bukan file.")
    if not is_readable(path.name):
        raise AppError(415, "Jenis file ini belum didukung. Gunakan PDF, DOCX, CSV, atau XLSX.")
    if path.stat().st_size > MAX_BYTES:
        raise AppError(413, "File terlalu besar. Batasnya 200 MB.")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.readers", str(path), str(start), str(sheet)],
            cwd=Path(__file__).parents[2],
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        raise AppError(422, "File terlalu lama dibaca, jadi prosesnya dihentikan.") from None
    if result.returncode != 0:
        raise AppError(422, "File tidak bisa dibaca. Mungkin rusak atau isinya bukan jenis file ini.")
    answer = json.loads(result.stdout)
    if "error" in answer:
        raise AppError(*answer["error"])
    return answer
