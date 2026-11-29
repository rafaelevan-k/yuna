import pytest

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import GOOD_ORIGIN


def test_unknown_origin_is_blocked():
    c = TestClient(app, headers={"Origin": "https://evil.example"})
    assert c.post("/api/chat/stream", json={"message": "jalankan cmd"}).status_code == 403
    assert c.get("/api/settings").status_code == 403
    assert c.post("/api/rag/index", json={"path": "C:/"}).status_code == 403


def test_get_chat_is_not_allowed(client):
    # GET bisa dipicu dari <img src>, jadi chat hanya lewat POST JSON
    assert client.get("/api/chat/stream", params={"message": "x"}).status_code == 405


def test_preflight_allows_private_network(client):
    r = client.options(
        "/api/chat/stream",
        headers={"Origin": GOOD_ORIGIN, "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "content-type"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-private-network"] == "true"


@pytest.mark.parametrize("method,path", [
    ("PUT", "/api/sessions/s1/project"),
    ("PATCH", "/api/sessions/s1"),
    ("DELETE", "/api/sessions/s1"),
])
def test_preflight_allows_every_method_the_frontend_uses(client, method, path):
    r = client.options(path, headers={"Origin": GOOD_ORIGIN, "Access-Control-Request-Method": method,
                                      "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200 and method in r.headers["access-control-allow-methods"]


def test_session_id_is_validated(client):
    r = client.post("/api/chat/stream", json={"message": "hi", "session_id": "../etc"})
    assert r.status_code == 422


def test_extra_origin_from_env(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("YUNA_ALLOWED_ORIGINS", "https://yuna.vercel.app/, https://x.dev")
    origins = Settings().origins
    assert "https://yuna.vercel.app" in origins and "https://x.dev" in origins


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
