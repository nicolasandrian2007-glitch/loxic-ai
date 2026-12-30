# The Windows app

A small window (Tauri) that starts the Python backend and shows the interface. Python and all packages
are included, so users need neither Python nor Node.js. They do need [Ollama](https://ollama.com/download),
and the app downloads the AI models itself from the page "Model AI".

| File | What it does |
|---|---|
| `src-tauri/src/main.rs` | The window. Starts the backend and opens web links in the user's browser |
| `runtime.py` | Collects Python, the packages, the backend and the interface into `runtime/` |
| `build.ps1` | Does everything and makes the installer |

The installer puts the app in `%LOCALAPPDATA%\LOXIC.AI`, for the current user only, without administrator
rights. Projects and the search index are in `%LOCALAPPDATA%\id.loxic.app\data`, apart from those of
`start.bat`. Uninstalling keeps them, unless the user ticks the box to delete them.

## Building

Needs the backend's `.venv` (run `start.bat` once) and two portable compilers in one folder, by default
`D:\LOXIC-Build`. Neither needs administrator rights:

- `mingw64` (the path may not contain spaces): the x86_64 / posix / seh / msvcrt zip from [WinLibs](https://winlibs.com), unpacked
- `rustup` and `cargo`: `rustup-init.exe` for `x86_64-pc-windows-gnu`, started with `RUSTUP_HOME` and
  `CARGO_HOME` set to these folders, and with `-y --no-modify-path --profile minimal`

```powershell
powershell -ExecutionPolicy Bypass -File desktop\build.ps1
```

A new version number goes into `tauri.conf.json`, `Cargo.toml` and `backend/app/main.py`.

The installer is not signed, because a certificate costs money. Windows SmartScreen therefore warns about
an unknown publisher: "More info", then "Run anyway".
