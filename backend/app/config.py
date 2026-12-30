import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Where LOXIC.AI keeps its own data. Never inside a folder the user allowed."""
    return Path(os.environ.get("LOXIC_DATA_DIR", REPO_ROOT / "data"))
