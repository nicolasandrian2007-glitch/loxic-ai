"""Native "choose folder" window.

A browser cannot tell us a folder's real path, so the backend asks Windows. Tk must
own its process's main thread, which is why this file runs as a separate process.
"""

import json
import subprocess
import sys
import threading

from .errors import AppError

_one_at_a_time = threading.Lock()


def ask_for_folder() -> str | None:
    """Show the window and return the chosen path, or None if cancelled."""
    if not _one_at_a_time.acquire(blocking=False):
        raise AppError(409, "Jendela pemilih folder sudah terbuka.")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.folder_dialog"],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode != 0:
            raise AppError(500, "Jendela pemilih folder gagal dibuka.")
        return json.loads(result.stdout)
    finally:
        _one_at_a_time.release()


def _main() -> None:
    import tkinter
    from tkinter import filedialog

    window = tkinter.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    chosen = filedialog.askdirectory(parent=window, title="Pilih folder penelitian", mustexist=True)
    # json keeps the output plain ASCII, so any folder name survives the pipe.
    print(json.dumps(chosen or None))


if __name__ == "__main__":
    _main()
