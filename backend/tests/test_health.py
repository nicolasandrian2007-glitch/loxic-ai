from fastapi.testclient import TestClient

from app.main import VERSION, app

client = TestClient(app, base_url="http://127.0.0.1")


def test_health_reports_ok():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == VERSION


def test_unknown_host_is_rejected():
    response = client.get("/api/health", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_other_origins_get_no_cors_access():
    response = client.get("/api/health", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers
