import json
import sqlite3

from app.core.config import get_settings
from app.services import memory
from app.services import settings_store as store
from app.services.chat import compaction, orchestrator


def run(message, sid="s1", mode="chat"):
    return "".join(orchestrator.chat_stream(message, mode, sid))


def usage_event(out: str) -> dict:
    block = out.split("event: usage\n", 1)[1]
    return json.loads(block.split("\n", 1)[0].removeprefix("data: "))


def test_reply_reports_provider_usage(monkeypatch, client):
    def fake(provider, model, system, messages, mode, usage=None):
        yield "halo"
        usage.update(input=1200, output=300)

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    out = run("halo")
    assert usage_event(out) == {"used": 1500, "limit": 1_000_000, "estimated": False}
    assert out.endswith("event: end\ndata: [DONE]\n\n")

    # Dibaca lagi saat sesi dibuka / halaman dimuat ulang
    r = client.get("/api/chat/context", params={"session_id": "s1"})
    assert r.json() == {"used": 1500, "limit": 1_000_000, "estimated": False}


def test_estimate_when_provider_reports_nothing(monkeypatch, client):
    def fake(provider, model, system, messages, mode, **kw):
        yield "jawaban " * 50

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    event = usage_event(run("halo"))
    assert event["estimated"] is True and event["used"] > 0

    r = client.get("/api/chat/context", params={"session_id": "s1"}).json()
    assert r["estimated"] is True and r["used"] > 0


def test_new_session_has_no_usage_yet(client):
    store.update_settings({"model": {"provider": "ollama", "model": "llama3:8b"}})
    for mode in ("chat", "coding"):
        r = client.get("/api/chat/context", params={"session_id": "baru", "mode": mode}).json()
        assert r == {"used": 0, "limit": 8_192, "estimated": False}


def test_estimate_for_old_session_without_provider_numbers(client):
    memory.add_message("lama", "user", "halo " * 100)
    memory.add_message("lama", "assistant", "hai " * 100)
    r = client.get("/api/chat/context", params={"session_id": "lama"}).json()
    assert r["estimated"] is True and r["used"] > 100


def test_compaction_resets_stored_usage(monkeypatch):
    memory.touch_session("s1", "chat", "x")
    for i in range(6):
        memory.add_message("s1", "user", "u" * 3000)
        memory.add_message("s1", "assistant", "a" * 3000)
    memory.set_context_used("s1", 99_999)
    monkeypatch.setattr(compaction, "complete", lambda *a, **k: "RINGKASAN")
    monkeypatch.setenv("YUNA_COMPACT_TRIGGER_TOKENS", "1000")
    get_settings.cache_clear()

    assert compaction.compact("s1", "anthropic", "claude-opus-5-5", 1_000_000)
    assert memory.get_context_used("s1") is None


def test_old_database_gets_new_column(tmp_path, monkeypatch):
    db = tmp_path / "old" / "session_memory.db"
    db.parent.mkdir()
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE sessions (id TEXT PRIMARY KEY, mode TEXT NOT NULL DEFAULT 'chat', title TEXT NOT NULL, "
        "title_source TEXT NOT NULL DEFAULT 'auto', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO sessions VALUES ('lama', 'chat', 'Judul', 'auto', '2026-01-01', '2026-01-01')")
    conn.commit()
    conn.close()
    monkeypatch.setenv("YUNA_DATA_DIR", str(db.parent))
    get_settings.cache_clear()

    memory.set_context_used("lama", 123)
    assert memory.get_context_used("lama") == 123
    assert memory.get_session("lama")["title"] == "Judul"  # data lama utuh
