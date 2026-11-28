import pytest

from app.core.config import get_settings
from app.services import memory
from app.services import settings_store as store
from app.services.chat import compaction, orchestrator
from app.services.llm import ProviderError


@pytest.fixture
def summarizer(monkeypatch):
    """Model palsu untuk meringkas + jalankan compaction secara sinkron."""
    prompts = []

    def fake_complete(provider, model, system, prompt, max_tokens=4000):
        prompts.append(prompt)
        return f"RINGKASAN-{len(prompts)}"

    monkeypatch.setattr(compaction, "complete", fake_complete)
    monkeypatch.setattr(compaction, "run_in_background", lambda fn: fn())
    monkeypatch.setenv("YUNA_COMPACT_TRIGGER_TOKENS", "2000")
    get_settings.cache_clear()
    return prompts


@pytest.fixture
def llm(monkeypatch):
    seen = []

    def fake(provider, model, system, messages, mode, **kw):
        seen.append({"system": system, "messages": messages})
        yield "jawaban " + "j" * 900

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    return seen


def run(message, sid="s1"):
    return "".join(orchestrator.chat_stream(message, "chat", sid))


def test_long_conversation_gets_compacted(summarizer, llm):
    # 5 giliran = 10 pesan: 6 terakhir tetap utuh, 4 sisanya cukup untuk diringkas
    for i in range(5):
        run(f"pertanyaan {i} " + "p" * 900)

    assert summarizer, "auto compact seharusnya sudah jalan"
    summary, upto = memory.get_summary("s1")
    assert summary.startswith("RINGKASAN-") and upto > 0

    run("pertanyaan berikutnya")
    sent = llm[-1]
    assert f"<ringkasan>\n{summary}\n</ringkasan>" in sent["system"]
    # Pesan yang sudah diringkas tidak dikirim lagi, tapi 6 pesan terakhir tetap utuh
    contents = [m["content"] for m in sent["messages"][:-1]]
    assert not any(c.startswith("pertanyaan 0") for c in contents)
    assert len(contents) <= compaction.KEEP_RECENT_MESSAGES + 2
    # Riwayat asli tetap utuh untuk UI
    assert len(memory.list_messages("s1")) == 12


def test_previous_summary_is_merged(summarizer, llm):
    for i in range(10):
        run(f"topik {i} " + "t" * 900)
    assert len(summarizer) >= 2
    # Prompt terakhir membawa ringkasan dari putaran sebelumnya
    assert "Ringkasan sebelumnya" in summarizer[-1]
    assert f"RINGKASAN-{len(summarizer) - 1}" in summarizer[-1]


def test_kept_messages_start_with_user():
    rows = [{"id": i, "role": "user" if i % 2 else "assistant", "content": "x"} for i in range(1, 12)]
    older, recent = compaction._split(rows)
    assert recent[0]["role"] == "user" and older[-1]["role"] == "assistant"
    assert len(recent) <= compaction.KEEP_RECENT_MESSAGES + 1


def test_short_conversation_is_not_compacted(summarizer, llm):
    run("halo")
    run("apa kabar")
    assert summarizer == []
    assert memory.get_summary("s1") == ("", 0)


def test_failed_summary_changes_nothing(monkeypatch, llm):
    attempts = []

    def failing(*a, **k):
        attempts.append(1)
        raise ProviderError("rate limit")

    monkeypatch.setattr(compaction, "complete", failing)
    monkeypatch.setattr(compaction, "run_in_background", lambda fn: fn())
    monkeypatch.setenv("YUNA_COMPACT_TRIGGER_TOKENS", "2000")
    get_settings.cache_clear()
    for i in range(5):
        run(f"pertanyaan {i} " + "p" * 900)
    assert attempts, "compaction seharusnya sudah dicoba"
    assert memory.get_summary("s1") == ("", 0)
    assert len(llm[-1]["messages"]) > 1  # tetap jalan dengan riwayat biasa


def test_toggle_off_disables_and_ignores_summary(summarizer, llm, client):
    memory.add_message("s1", "user", "lama")
    memory.add_message("s1", "assistant", "lama juga")
    memory.set_summary("s1", "RINGKASAN-LAMA", 2)

    r = client.post("/api/settings", json={"auto_compact": False})
    assert r.json()["auto_compact"] is False
    for i in range(4):
        run(f"pertanyaan {i} " + "p" * 900)
    assert summarizer == []
    assert "RINGKASAN-LAMA" not in llm[-1]["system"]
    assert llm[-1]["messages"][0]["content"] == "lama"  # riwayat penuh dipakai lagi


def test_trigger_scales_with_small_context():
    assert compaction.trigger_tokens(1_000_000) == get_settings().compact_trigger_tokens
    assert compaction.trigger_tokens(8_192) == 2_048


def test_new_chat_clears_summary():
    memory.add_message("s1", "user", "x")
    memory.set_summary("s1", "R", 1)
    memory.clear_session("s1")
    assert memory.get_summary("s1") == ("", 0)
