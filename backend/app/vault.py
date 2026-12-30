"""Keys for online services, encrypted by Windows for the user's own account (DPAPI).

A copy of the database is useless on another computer or in another account. The interface
only ever gets the last characters of a key, never the key itself.
"""

import ctypes
import re
import sys
from ctypes import wintypes

from .db import connect
from .errors import AppError

UNSUPPORTED = "Menyimpan kunci API baru didukung di Windows."


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _windows(function: str, content: bytes) -> bytes:
    if sys.platform != "win32":
        raise AppError(501, UNSUPPORTED)
    buffer = ctypes.create_string_buffer(content, len(content))
    given, made = _Blob(len(content), buffer), _Blob()
    no_window = 1  # CRYPTPROTECT_UI_FORBIDDEN
    call = getattr(ctypes.WinDLL("crypt32"), function)
    if not call(ctypes.byref(given), None, None, None, None, no_window, ctypes.byref(made)):
        raise AppError(500, "Windows tidak bisa membuka kunci API yang tersimpan. Hapus kuncinya, lalu masukkan lagi.")
    try:
        return ctypes.string_at(made.data, made.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(made.data)


def clean(key: str) -> str:
    """The key as pasted, without the spaces around it. Anything odd could break a header."""
    key = key.strip()
    if not re.fullmatch(r"[\x21-\x7e]{16,400}", key):
        raise AppError(422, "Ini bukan kunci API yang lengkap. Salin lagi seluruhnya, tanpa spasi.")
    return key


def save(service: str, key: str) -> None:
    secret = _windows("CryptProtectData", key.encode())
    with connect() as db:
        db.execute(
            "INSERT INTO api_keys (service, secret, ending) VALUES (?, ?, ?) "
            "ON CONFLICT (service) DO UPDATE SET secret = excluded.secret, ending = excluded.ending",
            (service, secret, key[-4:]),
        )


def key_of(service: str) -> str | None:
    with connect() as db:
        row = db.execute("SELECT secret FROM api_keys WHERE service = ?", (service,)).fetchone()
    return _windows("CryptUnprotectData", row["secret"]).decode() if row else None


def endings() -> dict[str, str]:
    with connect() as db:
        return {row["service"]: row["ending"] for row in db.execute("SELECT service, ending FROM api_keys")}


def delete(service: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM api_keys WHERE service = ?", (service,))
