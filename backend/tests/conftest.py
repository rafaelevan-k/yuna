import os
import tempfile

import pytest

# Pastikan import app tidak pernah menyentuh data asli
os.environ["YUNA_DATA_DIR"] = tempfile.mkdtemp(prefix="yuna-test-")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

GOOD_ORIGIN = "http://localhost:5173"
API_KEY_ENVS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY",
                "GROQ_API_KEY", "GEMINI_API_KEY", "MISTRAL_API_KEY")


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Setiap test punya folder data sendiri dan tanpa API key dari env."""
    monkeypatch.setenv("YUNA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("YUNA_MAIL_SCHEDULER", "false")  # tidak ada thread pengirim email di test
    for k in API_KEY_ENVS:
        monkeypatch.delenv(k, raising=False)
    get_settings.cache_clear()
    get_settings().ensure_dirs()
    from app.services.chat import orchestrator

    orchestrator._active_files.clear()
    orchestrator._busy_sessions.clear()
    # Auto compact tidak boleh memanggil model sungguhan di test (lihat test_compaction.py)
    from app.services.chat import compaction

    monkeypatch.setattr(compaction, "run_in_background", lambda fn: None)
    from app.services.chat import learning, titles

    monkeypatch.setattr(titles, "run_in_background", lambda fn: None)
    monkeypatch.setattr(learning, "run_in_background", lambda fn: None)
    learning._pending.clear()
    # Test lama ditulis untuk pengguna bernama Revs; test perkenalan menghapus namanya sendiri
    from app.services import profile

    profile.set_name("Revs")
    titles._pending.clear()
    compaction._compacting.clear()
    # Jangan menyentuh AivisSpeech sungguhan yang mungkin sedang berjalan di PC
    from app.services.tts import aivis

    monkeypatch.setattr(aivis, "list_voices", lambda timeout=3.0: None)
    monkeypatch.setattr(aivis, "is_running", lambda: False)
    # Jangan membaca daftar aplikasi asli di PC (lambat dan beda di tiap komputer)
    from app.services.system_actions import installed

    monkeypatch.setattr(installed, "_read_start_apps", lambda: [])
    monkeypatch.setattr(installed, "_cache", None)
    from app.services.system_actions import choice

    choice._pending.clear()
    # Jangan pernah mengirim email sungguhan
    from app.services.mail import drafting, sender

    drafting._pending.clear()
    from app.services.mail import inbox, reading

    reading._listed.clear()
    inbox.reset_check()

    def no_imap(*args, **kwargs):
        raise AssertionError("test mencoba membuka Gmail sungguhan")

    monkeypatch.setattr(inbox, "_connect", no_imap)

    def no_smtp(*args, **kwargs):
        raise AssertionError("test mencoba mengirim email sungguhan")

    monkeypatch.setattr(sender, "send", no_smtp)
    # Jangan pernah memanggil Google sungguhan
    from app.services.gcal import api as gcal_api, assistant as gcal_assistant, oauth as gcal_oauth

    def no_google(*args, **kwargs):
        raise AssertionError("test mencoba memanggil Google sungguhan")

    monkeypatch.setattr(gcal_api, "_send", no_google)
    monkeypatch.setattr(gcal_oauth, "_token_request", no_google)
    monkeypatch.setattr(gcal_oauth.webbrowser, "open", lambda url: True)
    monkeypatch.setattr(gcal_oauth, "_revoke", no_google)

    # Telegram: tidak pernah dihubungi sungguhan, tidak ada thread bot, kirim langsung (tanpa thread)
    from app.services.telegram import bot as tg_bot, notify as tg_notify, store as tg_store

    def no_telegram(*a, **k):
        raise AssertionError("test mencoba menghubungi Telegram sungguhan")

    monkeypatch.setattr(tg_bot, "_call", no_telegram)
    monkeypatch.setattr(tg_bot, "start", lambda: None)
    monkeypatch.setattr(tg_notify, "_spawn", lambda fn: fn())
    tg_notify._presence.update(seen=0.0, idle=0)
    tg_store.clear_pairing()
    gcal_api.clear_cache()
    gcal_assistant._undo.clear()
    gcal_oauth.stop()
    gcal_oauth._token.update(value="", expires=0.0)
    gcal_oauth._set_status("idle")
    # Anggap Spotify / Apple Music tidak terpasang, kecuali test-nya mengatur sendiri
    from app.services.system_actions import media

    monkeypatch.setattr(media, "_uri_registered", lambda scheme: False)
    # Jangan mencari lagu sungguhan di internet
    monkeypatch.setattr(media, "spotify_track", lambda query: None)
    monkeypatch.setattr(media, "apple_song", lambda query: None)
    # Jangan menekan tombol di aplikasi Apple Music sungguhan
    monkeypatch.setattr(media.apple_music, "play_track", lambda title: False)
    yield tmp_path / "data"
    get_settings.cache_clear()


@pytest.fixture
def client():
    return TestClient(app, headers={"Origin": GOOD_ORIGIN})


@pytest.fixture
def uploads(data_dir):
    d = data_dir / "uploads"

    def _add(name: str, content: bytes = b"hello") -> str:
        (d / name).write_bytes(content)
        return name

    return _add
