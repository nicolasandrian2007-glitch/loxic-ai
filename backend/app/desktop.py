"""Starts the installed app: `python -m app.desktop <folder with the built interface>`.

The window (desktop/src-tauri) starts this, reads the address from the first line, and holds
the other end of stdin. When the window is gone, however it ended, stdin closes and so does this.
"""

import os
import socket
import sys
import threading

import uvicorn
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from .config import APP_ORIGINS, data_dir
from .main import app

# Usually the same, because the window remembers small choices per address.
PORT = 18765


class Interface(StaticFiles):
    """Always asks whether a page changed, or an update of the app would still show the old one."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def main() -> None:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    # Without a console, errors would vanish. Only errors: requests are not logged.
    sys.stderr = open(folder / "loxic.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115

    listener = _listen()
    address = f"http://127.0.0.1:{listener.getsockname()[1]}"
    APP_ORIGINS.clear()
    APP_ORIGINS.add(address)
    app.mount("/", Interface(directory=sys.argv[1], html=True))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    threading.Thread(target=_end_with_window, args=(_take_stdin(),), daemon=True).start()
    # The socket already accepts connections, so the window can open the address at once.
    print(address, flush=True)
    server.run(sockets=[listener])


def _listen() -> socket.socket:
    listener = socket.socket()
    # Windows would otherwise let another program take the same port.
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        listener.bind(("127.0.0.1", PORT))
    except OSError:
        listener.bind(("127.0.0.1", 0))
    listener.listen(100)
    return listener


def _take_stdin() -> int:
    """The pipe to the window, out of reach of the programs this starts, such as the document
    readers. They would inherit it, and Windows makes them wait as long as it is being read."""
    pipe = os.dup(0)
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)
    return pipe


def _end_with_window(pipe: int) -> None:
    while os.read(pipe, 1024):
        pass
    # Not a clean stop on purpose: a job may be waiting for the AI for minutes. Everything
    # stored is written in transactions, and moving files can be undone after a crash.
    os._exit(0)


if __name__ == "__main__":
    main()
