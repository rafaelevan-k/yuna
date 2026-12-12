import pytest

from app.services import memory
from app.services.chat import orchestrator, titles
from app.services.llm import ProviderError


@pytest.fixture
def llm(monkeypatch):
    def fake(provider, model, system, messages, mode, **kw):
        yield "Kombinasi indexing dan caching bikin query 10x lebih cepat."

    monkeypatch.setattr(orchestrator, "stream_reply", fake)


@pytest.fixture
def titler(monkeypatch):
    """Model palsu untuk judul + jalankan secara sinkron."""
    calls = []

    def fake_complete(provider, model, system, prompt, max_tokens=4000):
        calls.append(prompt)
        return '"Judul: Optimasi query database."'

    monkeypatch.setattr(titles, "complete", fake_complete)
    monkeypatch.setattr(titles, "run_in_background", lambda fn: fn())
    return calls


def run(message, mode="chat", sid="s1"):
    return "".join(orchestrator.chat_stream(message, mode, sid))


# ------------------------------------------------------------------ judul
@pytest.mark.parametrize("raw,clean", [
    ('"Optimasi query database."', "Optimasi query database"),
    ("Judul: Rencana belajar Vue", "Rencana belajar Vue"),
    ("**Debug error CORS**\nPenjelasan tambahan", "Debug error CORS"),
])
def test_clean_title(raw, clean):
    assert titles.clean_title(raw) == clean


def test_fallback_title_cuts_at_word_boundary():
    long = "tolong jelaskan perbedaan antara composable dan mixin di Vue 3 secara detail"
    t = memory.fallback_title(long)
    assert t.endswith("…") and len(t) <= 49 and not t[:-1].endswith(" ")
    assert memory.fallback_title("   halo\n yuna ") == "halo yuna"


def test_first_reply_gets_fallback_then_smart_title(llm, titler):
    run("gimana cara bikin query database lebih cepat?")
    session = memory.get_session("s1")
    assert session["title"] == "Optimasi query database"
    assert session["title_source"] == "smart"
    assert "Revs: gimana cara bikin query" in titler[0]

    run("kalau pakai redis gimana?")
    assert len(titler) == 1  # judul smart tidak dibuat ulang


def test_title_failure_keeps_fallback(llm, monkeypatch):
    def failing(*a, **k):
        raise ProviderError("rate limit")

    monkeypatch.setattr(titles, "complete", failing)
    monkeypatch.setattr(titles, "run_in_background", lambda fn: fn())
    run("gimana cara bikin query database lebih cepat?")
    session = memory.get_session("s1")
    assert session["title"] == "gimana cara bikin query database lebih cepat?"
    assert session["title_source"] == "auto"


def test_manual_title_is_never_overwritten(llm, titler, client):
    memory.touch_session("s1", "chat", "pesan awal")
    r = client.patch("/api/sessions/s1", json={"title": "Catatan pribadi"})
    assert r.status_code == 200 and r.json()["title"] == "Catatan pribadi"
    run("lanjut")
    assert memory.get_session("s1")["title"] == "Catatan pribadi"
    assert titler == []


# ------------------------------------------------------------------ daftar & API
def test_sessions_are_listed_per_mode_newest_first(llm, client):
    run("soal chat pertama", sid="c1")
    run("soal coding", mode="coding", sid="k1")
    run("soal chat kedua", sid="c2")

    chat = client.get("/api/sessions", params={"mode": "chat"}).json()["sessions"]
    coding = client.get("/api/sessions", params={"mode": "coding"}).json()["sessions"]
    assert [s["id"] for s in chat] == ["c2", "c1"]
    assert [s["id"] for s in coding] == ["k1"]
    assert chat[0]["message_count"] == 2

    run("balik ke sesi pertama", sid="c1")
    chat = client.get("/api/sessions", params={"mode": "chat"}).json()["sessions"]
    assert chat[0]["id"] == "c1"


def test_failed_reply_does_not_create_session(monkeypatch, client):
    def failing(*a, **k):
        raise ProviderError("API key belum diisi")
        yield  # pragma: no cover

    monkeypatch.setattr(orchestrator, "stream_reply", failing)
    run("halo")
    assert client.get("/api/sessions").json()["sessions"] == []


def test_old_conversations_are_backfilled(client):
    memory.add_message("lama-1", "user", "percakapan dari sebelum ada daftar sesi")
    memory.add_message("lama-1", "assistant", "oke")
    sessions = client.get("/api/sessions").json()["sessions"]
    assert sessions[0]["id"] == "lama-1"
    assert sessions[0]["title"] == "percakapan dari sebelum ada daftar sesi"


def test_delete_session_removes_everything(llm, client):
    run("hapus aku nanti")
    memory.set_summary("s1", "ringkasan", 1)
    assert client.delete("/api/sessions/s1").status_code == 204
    assert memory.get_session("s1") is None
    assert memory.get_history("s1") == []
    assert memory.get_summary("s1") == ("", 0)
    assert client.get("/api/sessions").json()["sessions"] == []


def test_session_api_validation(client):
    assert client.patch("/api/sessions/nope", json={"title": "x"}).status_code == 404
    assert client.patch("/api/sessions/s1", json={"title": ""}).status_code == 422
    assert client.get("/api/sessions", params={"mode": "lain"}).status_code == 422
    assert client.delete("/api/sessions/..%2Fx").status_code in (404, 422)


def test_legacy_roles_are_hidden_from_history(client):
    """Data versi lama berisi role lain (mis. tool_pending); endpoint tidak boleh error."""
    memory.add_message("lama", "user", "buka D:\\Kuliah")
    memory.add_message("lama", "tool_pending", "D:\\Kuliah")
    memory.add_message("lama", "assistant", "Berhasil membuka")
    r = client.get("/api/chat/history", params={"session_id": "lama"})
    assert r.status_code == 200
    assert [m["role"] for m in r.json()["messages"]] == ["user", "assistant"]
    assert client.get("/api/sessions").json()["sessions"][0]["message_count"] == 2
