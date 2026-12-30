import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A client with its own empty database, never the user's real one."""
    monkeypatch.setenv("LOXIC_DATA_DIR", str(tmp_path / "app-data"))
    # Test folders live in Windows' temp folder, which is itself inside AppData.
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture
def research(tmp_path):
    folder = tmp_path / "skripsi"
    (folder / "jurnal").mkdir(parents=True)
    (folder / "jurnal" / "ph-air.pdf").write_bytes(b"12345")
    (folder / "Catatan.docx").write_bytes(b"x")
    (tmp_path / "secret").mkdir()
    (tmp_path / "secret" / "private.txt").write_text("secret")
    return folder
