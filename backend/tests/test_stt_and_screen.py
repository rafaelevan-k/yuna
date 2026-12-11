import json
from types import SimpleNamespace

import pytest

from app.services import memory, screen, stt
from app.services.chat import orchestrator


# ------------------------------------------------------------------ speech-to-text
class FakeWhisper:
    def __init__(self):
        self.calls = []

    def transcribe(self, path, **kw):
        self.calls.append((open(path, "rb").read(), kw))
        return iter([SimpleNamespace(text=" buka notepad "), SimpleNamespace(text="yuna")]), None


@pytest.fixture
def whisper(monkeypatch):
    model = FakeWhisper()
    monkeypatch.setattr(stt, "_load", lambda: model)
    return model


def test_transcribe_endpoint(client, whisper):
    r = client.post("/api/stt", files={"audio": ("rekaman.webm", b"OggS-audio", "audio/webm")})
    assert r.status_code == 200 and r.json() == {"text": "buka notepad yuna"}
    audio, options = whisper.calls[0]
    assert audio == b"OggS-audio"
    assert options["language"] == "id" and options["vad_filter"] is True
    assert "Yuna" in options["initial_prompt"]  # petunjuk kosakata ikut dikirim


def test_transcribe_rejects_empty_or_huge_audio(client, whisper):
    r = client.post("/api/stt", files={"audio": ("rekaman.webm", b"", "audio/webm")})
    assert r.status_code == 400 and "kosong" in r.json()["detail"]
    big = b"x" * (stt.MAX_AUDIO_BYTES + 1)
    r = client.post("/api/stt", files={"audio": ("rekaman.webm", big, "audio/webm")})
    assert r.status_code == 400 and "terlalu panjang" in r.json()["detail"]
    assert whisper.calls == []


def test_missing_whisper_package_is_explained(client, monkeypatch):
    monkeypatch.setattr(stt, "_model", None)
    monkeypatch.setattr(stt, "available", lambda: False)
    r = client.post("/api/stt", files={"audio": ("rekaman.webm", b"audio", "audio/webm")})
    assert r.status_code == 400 and "faster-whisper" in r.json()["detail"]


# ------------------------------------------------------------------ lihat layar
@pytest.mark.parametrize("text,expected", [
    ("Yuna, lihat layarku dong", True),
    ("liat layar aku, ini error apa?", True),
    ("cek layar", True),
    ("apa yang ada di layar?", True),
    ("can you look at my screen", True),
    ("gimana cara screenshot di windows?", False),
    ("layar laptopku retak", False),
    ("lihat file laporan.pdf", False),
])
def test_screen_requests(text, expected):
    assert screen.wants_screen(text) is expected


@pytest.fixture
def fake_capture(monkeypatch, tmp_path):
    from app.services.files import uploads_dir

    def capture():
        uploads_dir().mkdir(parents=True, exist_ok=True)
        (uploads_dir() / "layar-20261201-090000.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        return "layar-20261201-090000.png"

    monkeypatch.setattr(screen, "capture", capture)


def test_look_at_my_screen_sends_a_screenshot(monkeypatch, fake_capture):
    seen = {}

    def fake(provider, model, system, messages, mode, **kw):
        seen["messages"] = messages
        yield "Itu error import, Revs."

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    out = "".join(orchestrator.chat_stream("yuna lihat layarku, ini kenapa?", "chat", "s1"))

    event = out.split("event: attachment\n", 1)[1].split("\n", 1)[0].removeprefix("data: ")
    assert json.loads(event) == {"attachment": "layar-20261201-090000.png"}
    assert seen["messages"][-1]["images"][0]["media_type"] == "image/png"
    # Tersimpan di riwayat sebagai lampiran, jadi gambarnya tampil lagi saat sesi dibuka
    history = memory.list_messages("s1")
    assert history[0]["attachment"] == "layar-20261201-090000.png"


def test_screen_error_is_reported(monkeypatch):
    def broken():
        raise screen.ScreenError("Layar tidak bisa diambil: no display")

    monkeypatch.setattr(screen, "capture", broken)
    monkeypatch.setattr(orchestrator, "stream_reply", lambda *a, **k: iter(["x"]))
    out = "".join(orchestrator.chat_stream("lihat layarku", "chat", "s1"))
    assert "event: error\ndata: Layar tidak bisa diambil" in out


def test_screen_endpoint(client, fake_capture):
    assert client.post("/api/screen").json() == {"filename": "layar-20261201-090000.png"}


# ------------------------------------------------------------------ wake word "Yuna"
class ScriptedWhisper:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def transcribe(self, path, **kw):
        self.calls.append(kw)
        return iter([SimpleNamespace(text=self.text)]), None


@pytest.mark.parametrize(
    "text, wake, command",
    [
        ("Yuna", True, ""),
        ("Hai Yuna!", True, ""),
        ("Oke, Juna, buka notepad", True, "buka notepad"),
        ("yuuna tolong putar lagu", True, "tolong putar lagu"),
        ("kemarin aku ngobrol sama temanku soal Yuna", False, ""),
        ("selamat pagi semuanya", False, ""),
        ("", False, ""),
    ],
)
def test_split_wake(text, wake, command):
    assert stt.split_wake(text) == (wake, command)


def test_wake_endpoint_uses_small_model_then_main_model_for_the_command(client, monkeypatch):
    quick, full = ScriptedWhisper("Yuna buka note pad"), ScriptedWhisper("Yuna, buka Notepad.")
    monkeypatch.setattr(stt, "_load_wake", lambda: quick)
    monkeypatch.setattr(stt, "_load", lambda: full)
    r = client.post("/api/stt/wake", files={"audio": ("ucapan.wav", b"RIFF-audio", "audio/wav")})
    assert r.json() == {"wake": True, "command": "buka Notepad."}
    assert quick.calls[0]["beam_size"] == 1 and "Yuna" in quick.calls[0]["initial_prompt"]
    assert len(full.calls) == 1


def test_wake_endpoint_skips_main_model_when_not_called(client, monkeypatch):
    quick, full = ScriptedWhisper("halo semuanya"), ScriptedWhisper("x")
    monkeypatch.setattr(stt, "_load_wake", lambda: quick)
    monkeypatch.setattr(stt, "_load", lambda: full)
    r = client.post("/api/stt/wake", files={"audio": ("ucapan.wav", b"RIFF-audio", "audio/wav")})
    assert r.json() == {"wake": False, "command": ""}
    assert full.calls == []


def test_wake_endpoint_rejects_long_audio(client):
    big = b"x" * (stt.MAX_WAKE_BYTES + 1)
    r = client.post("/api/stt/wake", files={"audio": ("ucapan.wav", big, "audio/wav")})
    assert r.status_code == 400
