"""Folder sandbox: the only code that may turn user input into a path on disk.

A project can only reach folders the user explicitly allowed. `move_file` is the only
function in the whole app that changes the user's files, and it never overwrites one.
"""

import os
import stat
from collections.abc import Iterable, Iterator
from pathlib import Path

from .config import data_dir
from .errors import AppError

HIDDEN = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


def _is_network(path: str) -> bool:
    return path.replace("/", "\\").startswith("\\\\")


def _protected_dirs() -> list[Path]:
    names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")
    paths = [Path(os.environ[name]) for name in names if os.environ.get(name)]
    return [path.resolve() for path in [*paths, data_dir()]]


def check_new_folder(raw: str) -> Path:
    """Validate a folder the user wants to allow and return its real path."""
    # Checked before touching the path: merely opening a network path contacts that server.
    if _is_network(raw):
        raise AppError(400, "Folder jaringan belum didukung. Pilih folder di komputer ini.")
    if "\0" in raw or not Path(raw).is_absolute():
        raise AppError(400, "Alamat folder tidak valid.")
    try:
        path = Path(raw).resolve(strict=True)
    except OSError:
        raise AppError(404, "Folder tidak ditemukan.") from None
    if _is_network(str(path)):
        raise AppError(400, "Folder jaringan belum didukung. Pilih folder di komputer ini.")
    if not path.is_dir():
        raise AppError(400, "Yang dipilih bukan folder.")

    is_drive = path.parent == path
    holds_home = Path.home().resolve().is_relative_to(path)
    touches_protected = any(
        path.is_relative_to(protected) or protected.is_relative_to(path)
        for protected in _protected_dirs()
    )
    if is_drive or holds_home or touches_protected:
        raise AppError(
            400,
            "Folder ini terlalu luas atau berisi data sistem maupun data aplikasi. "
            "Pilih folder penelitian yang lebih spesifik.",
        )
    return path


def resolve_inside(root: str, relative: str) -> Path:
    """Return the real path of `relative` inside an allowed folder, or refuse."""
    allowed = Path(root)
    try:
        real_root = allowed.resolve(strict=True)
    except OSError:
        raise AppError(404, "Folder tidak ditemukan. Mungkin sudah dipindahkan atau dihapus.") from None
    # The folder was swapped for a link to somewhere else after it was allowed.
    if real_root != allowed:
        raise AppError(403, "Lokasi folder berubah. Hapus folder dari proyek, lalu pilih kembali.")

    denied = AppError(403, "Lokasi ini berada di luar folder yang diizinkan.")
    parts = relative.replace("\\", "/").split("/")
    # ":" covers drive letters and NTFS alternate data streams.
    if relative.startswith(("/", "\\")) or ".." in parts or ":" in relative or "\0" in relative:
        raise denied
    try:
        # resolve() follows links, so a link pointing outside fails the check below.
        path = (allowed / relative).resolve(strict=True)
    except OSError:
        raise AppError(404, "File atau folder tidak ditemukan.") from None
    if not path.is_relative_to(allowed):
        raise denied
    return path


def walk_files(root: str) -> Iterator[str]:
    """Relative paths of every visible file in an allowed folder and its subfolders."""
    pending = [""]
    while pending:
        folder = pending.pop()
        try:
            entries = list_folder(root, folder)
        except AppError:
            if folder == "":
                raise
            continue  # One unreadable subfolder should not hide the others.
        for entry in entries:
            path = f"{folder}/{entry['name']}" if folder else entry["name"]
            if entry["kind"] == "folder":
                pending.append(path)
            else:
                yield path


def file_state(root: str, relative: str) -> tuple[int, int]:
    """Size and modification time: enough to notice that a file was changed."""
    info = resolve_inside(root, relative).stat()
    return info.st_size, info.st_mtime_ns


def exists(root: str, relative: str) -> bool:
    try:
        resolve_inside(root, relative)
    except AppError as error:
        if error.status == 404:
            return False
        raise
    return True


def _without_links(root: str, relative: str) -> Path:
    """Like resolve_inside, but refuses links even when they lead to an allowed place."""
    path = resolve_inside(root, relative)
    if os.path.normcase(path) != os.path.normcase(Path(root) / relative):
        raise AppError(403, "Lokasi ini adalah tautan ke tempat lain, jadi tidak digunakan.")
    return path


def move_file(root: str, source: str, target: str) -> list[str]:
    """Move one file within an allowed folder. Returns the folders made for it."""
    start = _without_links(root, source)
    if not start.is_file():
        raise AppError(400, "Yang dipindahkan bukan file.")
    folder, _, name = target.replace("\\", "/").rpartition("/")
    if name in ("", ".", "..") or any(mark in name for mark in ':\0'):
        raise AppError(400, "Nama tujuan tidak valid.")

    made: list[str] = []
    try:
        reached = ""
        for part in filter(None, folder.split("/")):
            # The part before was checked, so mkdir cannot be led outside by a link.
            if part == ".." or any(mark in part for mark in ':\0'):
                raise AppError(403, "Lokasi ini berada di luar folder yang diizinkan.")
            reached = f"{reached}/{part}" if reached else part
            try:
                (Path(root) / reached).mkdir()
                made.append(reached)
            except FileExistsError:
                pass
            if not _without_links(root, reached).is_dir():
                raise AppError(409, "Nama folder tujuan sudah dipakai oleh sebuah file.")
        # On Windows, rename refuses to replace an existing file, so nothing can be lost.
        os.rename(start, _without_links(root, reached) / name)
    except FileExistsError:
        remove_empty_folders(root, made)
        raise AppError(409, "Sudah ada file dengan nama yang sama di tujuan.") from None
    except PermissionError:
        remove_empty_folders(root, made)
        raise AppError(403, "File sedang dibuka program lain atau dikunci Windows. Tutup file itu, lalu coba lagi.") from None
    except OSError:
        remove_empty_folders(root, made)
        raise AppError(400, "Windows menolak pemindahan ini. Mungkin alamat tujuannya terlalu panjang.") from None
    except AppError:
        remove_empty_folders(root, made)
        raise
    return made


def remove_empty_folders(root: str, folders: Iterable[str]) -> None:
    """Remove folders the app made, deepest first. Windows refuses if anything is inside."""
    for relative in sorted(folders, key=len, reverse=True):
        try:
            os.rmdir(_without_links(root, relative))
        except (AppError, OSError):
            continue


def list_folder(root: str, relative: str) -> list[dict]:
    """List one level of an allowed folder. Links and hidden items are left out."""
    path = resolve_inside(root, relative)
    if not path.is_dir():
        raise AppError(400, "Yang dibuka bukan folder.")
    entries = []
    try:
        with os.scandir(path) as items:
            for item in items:
                try:
                    if item.is_symlink() or item.is_junction() or item.name.startswith("."):
                        continue
                    info = item.stat(follow_symlinks=False)
                    if info.st_file_attributes & HIDDEN:
                        continue
                    is_dir = item.is_dir(follow_symlinks=False)
                except OSError:
                    continue  # Vanished or unreadable while listing.
                entries.append(
                    {
                        "name": item.name,
                        "kind": "folder" if is_dir else "file",
                        "size": None if is_dir else info.st_size,
                        "modified": info.st_mtime,
                    }
                )
    except PermissionError:
        raise AppError(403, "Windows tidak mengizinkan folder ini dibuka.") from None
    entries.sort(key=lambda entry: (entry["kind"] == "file", entry["name"].casefold()))
    return entries
