"""Caching (susunan prompt), anggaran konteks, file yang diingat, dan kunci per sesi."""
import pytest

from app.services import memory
from app.services import settings_store as store
from app.services.chat import budget, orchestrator
from app.services.llm import providers


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(provider, model, system, messages, mode, **kw):
        seen.append({"system": system, "messages": [dict(m) for m in messages]})
        yield "oke"

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    return seen


def run(message, mode="chat", sid="s1"):
    return "".join(orchestrator.chat_stream(message, mode, sid))


# ------------------------------------------------------------------ caching
def test_system_prompt_is_stable_and_history_is_clean(calls):
    run("halo")
    run("apa kabar?")
    first, second = calls
    assert first["system"] == second["system"]  # awalan identik → bisa di-cache
    assert "Sekarang:" not in second["system"]  # jam tidak lagi di system prompt
    assert second["messages"][-1]["content"].startswith("<konteks>")
    # Riwayat yang dikirim ulang = pesan mentah, persis seperti giliran sebelumnya
    assert second["messages"][0]["content"] == "halo"
    assert all("<konteks>" not in m["content"] for m in memory.get_history("s1"))


def test_anthropic_cache_breakpoint_on_last_history_message():
    msgs = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "<konteks>…</konteks>\n\nc", "images": [{"media_type": "image/png", "data": "x"}]},
    ]
    out = providers._anthropic_messages(msgs)
    assert "cache_control" not in out[0]["content"][-1]
    assert out[1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in out[2]["content"][-1]  # pesan baru unik, tidak di-cache
    assert out[2]["content"][0]["type"] == "image"


def test_retry_hint_reads_retry_after():
    class Err:
        class response:
            headers = {"retry-after": "20"}

    assert providers._retry_hint(Err()) == " Coba lagi dalam 20 detik."
    assert providers._retry_hint(object()) == " Coba lagi sebentar lagi."


# ------------------------------------------------------------------ context window
def test_fit_history_drops_oldest_first():
    hist = [{"role": "user", "content": "x" * 300}, {"role": "assistant", "content": "y" * 300},
            {"role": "user", "content": "z" * 30}]
    kept = budget.fit_history(hist, max_tokens=150)
    assert [m["content"][0] for m in kept] == ["y", "z"]


def test_small_context_model_stays_within_limit(calls, uploads):
    """Model lokal 8k token: riwayat dipangkas & file besar dipotong, total tetap muat."""
    store.update_settings({"model": {"provider": "ollama", "model": "llama3:8b"}})
    for i in range(30):
        memory.add_message("s1", "user", f"pertanyaan {i} " + "a" * 900)
        memory.add_message("s1", "assistant", f"jawaban {i} " + "b" * 900)
    uploads("besar.txt", ("isi file " * 20_000).encode())

    run("ringkas besar.txt")

    sent = calls[-1]
    total = budget.estimate_tokens(sent["system"]) + sum(budget.estimate_tokens(m["content"]) for m in sent["messages"])
    reserve = budget.output_reserve("openai_compatible", "chat", 8_192)
    assert total + reserve <= 8_192
    assert "dipotong supaya muat" in sent["messages"][-1]["content"]
    assert len(sent["messages"]) < 60  # riwayat lama dibuang


def test_history_token_budget_caps_large_models(calls, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("YUNA_HISTORY_TOKEN_BUDGET", "2000")
    get_settings.cache_clear()
    for i in range(20):
        memory.add_message("s1", "user", "u" * 1500)
        memory.add_message("s1", "assistant", "a" * 1500)
    run("halo")
    history = calls[-1]["messages"][:-1]
    assert sum(budget.estimate_tokens(m["content"]) for m in history) <= 2000


def test_context_limit_override_validated(client):
    ok = client.post("/api/settings", json={"providers": {"ollama": {"context_tokens": 32768}}})
    assert ok.json()["providers"]["ollama"]["context_tokens"] == 32768
    assert store.get_provider_config("ollama")["context_tokens"] == 32768
    assert client.post("/api/settings", json={"providers": {"ollama": {"context_tokens": 100}}}).status_code == 400
    client.post("/api/settings", json={"providers": {"ollama": {"context_tokens": 0}}})  # 0 = default
    assert store.get_provider_config("ollama")["context_tokens"] == 8_192


# ------------------------------------------------------------------ file yang diingat
def test_discussed_file_follows_for_a_few_turns(calls, uploads):
    uploads("catatan.txt", b"RAHASIA-ISI")
    run("jelaskan catatan.txt")
    for _ in range(orchestrator.FILE_FOLLOWUP_TURNS):
        run("terus poin keduanya gimana?")
    run("oke, ganti topik")

    with_file = ["RAHASIA-ISI" in c["messages"][-1]["content"] for c in calls]
    assert with_file == [True] * (1 + orchestrator.FILE_FOLLOWUP_TURNS) + [False]


# ------------------------------------------------------------------ satu jawaban per sesi
def test_second_request_in_same_session_is_refused(calls):
    first = orchestrator.chat_stream("halo", "chat", "s1")
    next(first)  # ": connected"
    next(first)  # sudah mulai menjawab → sesi terkunci

    blocked = run("pesan kedua", sid="s1")
    assert "event: error" in blocked and "masih menjawab" in blocked
    assert "event: error" not in run("sesi lain", sid="s2")

    list(first)  # selesai → kunci dilepas
    assert "event: error" not in run("sekarang boleh", sid="s1")
