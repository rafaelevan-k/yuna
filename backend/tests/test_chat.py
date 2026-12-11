import os
import time

import pytest

from app.services import memory
from app.services.chat import context, orchestrator
from app.services.chat.intents import FileIntent, detect_file_intent, needs_web_search
from app.services.llm import ProviderError


# ------------------------------------------------------------------ intents
@pytest.mark.parametrize("text,expected", [
    ("halo yuna, lagi apa?", False),
    ("kenapa kode ini error?", False),
    ("berita terbaru soal AI", True),
    ("cuaca hari ini di Jogja", True),
])
def test_web_search_detection(text, expected):
    assert needs_web_search(text) is expected


def test_file_intents(uploads, data_dir):
    assert detect_file_intent("file apa saja yang sudah diupload?") == FileIntent("list")
    assert detect_file_intent("ringkas laporan.pdf") is None  # belum ada file
    uploads("laporan_keuangan.pdf")
    uploads("catatan.txt")
    newer = time.time() + 5  # pastikan catatan.txt jelas paling baru
    os.utime(data_dir / "uploads" / "catatan.txt", (newer, newer))
    assert detect_file_intent("tolong ringkas laporan_keuangan") == FileIntent("file", "laporan_keuangan.pdf")
    # "file ini" = lampiran terbaru DI SESI INI; tanpa lampiran di sesi ini tidak menebak file sesi lain
    assert detect_file_intent("jelaskan isi file ini") is None
    assert detect_file_intent("jelaskan isi file ini", ["laporan_keuangan.pdf", "catatan.txt"]) == \
        FileIntent("file", "catatan.txt")
    assert detect_file_intent("hari ini aku capek banget") is None


# ------------------------------------------------------------------ history
def test_build_messages_normalizes_roles():
    hist = [{"role": "assistant", "content": "orphan"}, {"role": "user", "content": "a"},
            {"role": "assistant", "content": "b"}, {"role": "user", "content": "c"}]
    msgs = orchestrator.build_messages(hist, "d", [{"media_type": "image/png", "data": "x"}])
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[-1]["content"] == "c\n\nd"
    assert msgs[-1]["images"]


# ------------------------------------------------------------------ full flow
@pytest.fixture
def fake_llm(monkeypatch):
    calls = []

    def _stream(provider, model, system, messages, mode, **kw):
        calls.append({"provider": provider, "model": model, "system": system, "messages": messages})
        yield "Halo "
        yield "Revs!"

    monkeypatch.setattr(orchestrator, "stream_reply", _stream)
    monkeypatch.setattr(context, "web_search", lambda q: [{"title": "T", "snippet": "S", "url": "https://x.example"}])
    return calls


def run(message, mode="chat", sid="s1"):
    return "".join(orchestrator.chat_stream(message, mode, sid))


def test_history_and_web_context_reach_model(fake_llm):
    run("halo, ini Revs")
    out = run("berita terbaru hari ini?")
    assert "Halo " in out and out.endswith("event: end\ndata: [DONE]\n\n")

    last = fake_llm[-1]
    assert [m["content"] for m in last["messages"]][:2] == ["halo, ini Revs", "Halo Revs!"]
    assert "Hasil pencarian web" in last["messages"][-1]["content"]
    assert last["messages"][-1]["content"].endswith("berita terbaru hari ini?")
    assert "[INST]" not in last["system"]
    assert (last["provider"], last["model"]) == ("anthropic", "claude-opus-5-5")


def test_requested_file_is_attached_only_when_asked(fake_llm, uploads):
    uploads("catatan.txt", b"rahasia isi catatan")
    run("halo")
    assert "rahasia isi catatan" not in fake_llm[-1]["messages"][-1]["content"]
    run("jelaskan isi catatan.txt")
    assert "rahasia isi catatan" in fake_llm[-1]["messages"][-1]["content"]


def test_attachment_reaches_model_and_is_saved_with_message(client, fake_llm, uploads):
    uploads("catatan.txt", b"rahasia isi catatan")
    # Pertanyaan tidak menyebut file sama sekali, tapi file dilampirkan → tetap dibaca
    r = client.post("/api/chat/stream", json={"message": "pendapatmu?", "session_id": "s1",
                                              "attachment": "catatan.txt"})
    assert "Halo " in r.text
    assert "rahasia isi catatan" in fake_llm[-1]["messages"][-1]["content"]

    msgs = client.get("/api/chat/history", params={"session_id": "s1"}).json()["messages"]
    assert [(m["role"], m["attachment"]) for m in msgs] == [("user", "catatan.txt"), ("assistant", None)]


def test_attachment_skips_shortcut_intents(fake_llm, uploads):
    uploads("a.pdf")
    "".join(orchestrator.chat_stream("file apa saja yang sudah diupload?", "chat", "s1", attachment="a.pdf"))
    assert fake_llm  # dijawab model, bukan daftar file


def test_missing_attachment_is_an_error(fake_llm):
    out = "".join(orchestrator.chat_stream("cek", "chat", "s1", attachment="hilang.txt"))
    assert "event: error" in out and not fake_llm
    assert memory.get_history("s1") == []


def test_provider_error_is_shown_but_not_stored(monkeypatch):
    def failing(*a, **k):
        raise ProviderError("API key Anthropic belum diisi.")
        yield  # pragma: no cover

    monkeypatch.setattr(orchestrator, "stream_reply", failing)
    out = run("tes")
    assert "event: error\ndata: API key Anthropic belum diisi." in out
    assert memory.get_history("s1") == []


def test_list_files_answered_directly(fake_llm, uploads):
    uploads("a.pdf")
    out = run("file apa saja yang sudah diupload?")
    assert "a.pdf" in out and not fake_llm


def test_sse_escapes_newlines():
    assert orchestrator.sse("a\nb") == "data: a\ndata: b\n\n"


def test_stopped_stream_is_not_stored(fake_llm):
    gen = orchestrator.chat_stream("cerita panjang dong", "chat", "s1")
    next(gen)  # ": connected"
    next(gen)  # chunk pertama
    gen.close()  # user menekan stop / koneksi putus
    assert memory.get_history("s1") == []


# ------------------------------------------------------------------ history API
def test_history_endpoint_roundtrip(client, fake_llm):
    run("halo, ini Revs", sid="abc-1")
    r = client.get("/api/chat/history", params={"session_id": "abc-1"})
    msgs = r.json()["messages"]
    assert [(m["role"], m["content"]) for m in msgs] == [("user", "halo, ini Revs"), ("assistant", "Halo Revs!")]
    assert all(m["timestamp"] for m in msgs)

    assert client.delete("/api/chat/history", params={"session_id": "abc-1"}).status_code == 204
    assert client.get("/api/chat/history", params={"session_id": "abc-1"}).json() == {"messages": []}


def test_history_validates_session_id(client):
    assert client.get("/api/chat/history", params={"session_id": "../x"}).status_code == 422
