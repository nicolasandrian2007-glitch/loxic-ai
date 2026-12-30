from app.main import VERSION


def test_health_reports_ok(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == VERSION


def test_unknown_host_is_rejected(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_other_websites_cannot_send_commands(client):
    body = {"name": "x", "doc_type": "skripsi"}
    evil = client.post("/api/projects", json=body, headers={"origin": "https://evil.example"})
    assert evil.status_code == 403
    assert client.get("/api/projects").json() == []
    ours = client.post("/api/projects", json=body, headers={"origin": "http://127.0.0.1:5173"})
    assert ours.status_code == 201
