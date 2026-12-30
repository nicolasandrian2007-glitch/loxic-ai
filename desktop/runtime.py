"""Collects everything the installed app needs into desktop/runtime: Python, the packages, the
backend and the built interface. Run it with the backend's own Python (see build.ps1)."""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "desktop" / "runtime"
PYTHON = Path(sys.base_prefix)
# Parts of Python that only developers need.
NOT_FROM_PYTHON = shutil.ignore_patterns(
    "__pycache__", "site-packages", "test", "tests", "idlelib", "turtledemo", "ensurepip", "lib2to3", "venv",
    "_test*", "xxlimited*", "*.pdb", "demos", "tzdata", "*.lib", "*.sh",
)  # fmt: skip
# Chroma asks for these, but only uses them for running in a cluster or with its own AI model.
# LOXIC.AI does neither. Together they are more than a third of the size.
UNUSED = ["kubernetes", "onnxruntime", "tokenizers", "huggingface_hub", "hf_xet"]


def main() -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    python, packages = TARGET / "python", TARGET / "packages"
    python.mkdir(parents=True)
    for name in ("python.exe", "python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(PYTHON / name, python)
    for name in ("DLLs", "Lib", "tcl"):
        shutil.copytree(PYTHON / name, python / name, ignore=NOT_FROM_PYTHON)
    # With this file Python looks nowhere else: not in the user's own Python, nor in PYTHONPATH.
    (python / "python313._pth").write_text("Lib\nDLLs\n..\\packages\n..\\backend\n", encoding="utf-8")

    # The same versions as the ones that were tested.
    tested = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout
    versions = ROOT / "desktop" / "versions.txt"
    versions.write_text(tested, encoding="utf-8")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-compile", "--only-binary", ":all:",
         "--target", str(packages), "-r", str(ROOT / "backend" / "requirements.txt"), "-c", str(versions)],
        check=True,
    )  # fmt: skip
    for name in UNUSED:
        shutil.rmtree(packages / name)
    shutil.rmtree(packages / "bin", ignore_errors=True)

    shutil.copytree(ROOT / "backend" / "app", TARGET / "backend" / "app", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "frontend" / "dist", TARGET / "web")
    # Compiled now, so that the first start is not slower than the later ones.
    subprocess.run([str(python / "python.exe"), "-m", "compileall", "-q", "-j", "0", str(TARGET)], check=False)
    size = sum(file.stat().st_size for file in TARGET.rglob("*") if file.is_file())
    print(f"runtime: {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
