import json

import pytest

from app.core.config import get_settings
from app.services import settings_store as store


def test_defaults(client):
    body = client.get("/api/settings").json()
    assert body["model"] == {"provider": "anthropic", "model": "claude-opus-5-5"}
    assert "chat" not in body and "coding" not in body
    assert body["tts"] == {"engine": "edge", "voice": "id-ID-GadisNeural"}
    assert "deepseek" in body["providers"]
    assert body["providers"]["deepseek"]["default_base_url"] == "https://api.deepseek.com"
    # Semua preset kecuali "custom" punya base URL default (jadi cukup isi API key)
    assert all(p["default_base_url"] for pid, p in body["providers"].items() if pid != "custom")


def test_key_is_masked_and_never_returned(client):
    r = client.post("/api/settings", json={
        "model": {"provider": "deepseek", "model": "deepseek-flash"},
        "providers": {"deepseek": {"api_key": "sk-deepseekabcdefghij9876"}},
    })
    assert r.status_code == 200
    assert "deepseekabcdefghij" not in r.text
    assert r.json()["providers"]["deepseek"]["key_masked"] == "sk-deep…9876"
    assert store.get_api_key("deepseek") == "sk-deepseekabcdefghij9876"


def test_empty_key_keeps_old_and_clear_removes(client):
    client.post("/api/settings", json={"providers": {"openai": {"api_key": "sk-old-key-123456789"}}})
    client.post("/api/settings", json={"providers": {"openai": {"api_key": ""}}})
    assert store.get_api_key("openai") == "sk-old-key-123456789"
    r = client.post("/api/settings", json={"clear_keys": ["openai"]})
    assert r.json()["providers"]["openai"]["key_configured"] is False


def test_env_key_fallback(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-from-env-1234567890")
    assert store.get_api_key("deepseek") == "sk-from-env-1234567890"
    assert store.public_settings()["providers"]["deepseek"]["key_source"] == "env"


@pytest.mark.parametrize("url,ok", [
    ("http://evil.example/v1", False),
    ("ftp://x", False),
    ("https://api.groq.com/openai/v1", True),
    ("http://localhost:1234/v1", True),
    ("http://[::1]:8080", True),
])
def test_base_url_validation(url, ok):
    if ok:
        store.update_settings({"providers": {"groq": {"base_url": url}}})
    else:
        with pytest.raises(store.SettingsError):
            store.update_settings({"providers": {"groq": {"base_url": url}}})


def test_empty_base_url_resets_to_default():
    store.update_settings({"providers": {"groq": {"base_url": "https://proxy.example/v1"}}})
    store.update_settings({"providers": {"groq": {"base_url": ""}}})
    assert store.get_provider_config("groq")["base_url"] == "https://api.groq.com/openai/v1"


def test_invalid_patches_rejected(client):
    assert client.post("/api/settings", json={"model": {"provider": "bogus"}}).status_code == 400
    assert client.post("/api/settings", json={"model": {"provider": "custom", "model": "m"}}).status_code == 400
    assert client.post("/api/settings", json={"model": {"model": "bad model; rm"}}).status_code == 422
    assert client.post("/api/settings", json={"tts": {"engine": "nope"}}).status_code == 400
    assert client.post("/api/settings", json={"tts": {"voice": "nope"}}).status_code == 400


def test_tts_engine_switch_resets_voice(client):
    r = client.post("/api/settings", json={"tts": {"engine": "coqui"}})
    assert r.json()["tts"] == {"engine": "coqui", "voice": "sample_yuna"}


def test_migrates_old_formats():
    """Format lama: key di "keys" dan model per mode ("chat"/"coding") → satu model (dari chat)."""
    get_settings().settings_path.write_text(json.dumps({
        "chat": {"provider": "openai", "model": "gpt-5"},
        "coding": {"provider": "deepseek", "model": "deepseek-v4-pro"},
        "keys": {"anthropic": "sk-ant-old-key-1234567890"},
    }))
    assert store.get_api_key("anthropic") == "sk-ant-old-key-1234567890"
    assert store.get_model_config() == {"provider": "openai", "model": "gpt-5"}

    store.update_settings({})  # simpan ulang → file memakai format baru
    saved = json.loads(get_settings().settings_path.read_text())
    assert saved["model"] == {"provider": "openai", "model": "gpt-5"}
    assert "chat" not in saved and "coding" not in saved


def test_same_model_for_both_modes(client, monkeypatch):
    from app.services.chat import orchestrator

    client.post("/api/settings", json={"model": {"provider": "deepseek", "model": "deepseek-flash"}})
    used = []

    def fake(provider, model, system, messages, mode, **kw):
        used.append((provider, model, mode))
        yield "ok"

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    for mode in ("chat", "coding"):
        "".join(orchestrator.chat_stream("halo", mode, "s"))
    assert used == [("deepseek", "deepseek-flash", "chat"), ("deepseek", "deepseek-flash", "coding")]


# ---------------------------------------------------------------- persona
def test_persona_defaults_and_custom(client):
    from app.services.chat.context import build_system_prompt
    from app.services.chat.prompts import DEFAULT_PERSONAS

    body = client.get("/api/settings").json()
    assert body["persona"] == {"chat": "", "coding": ""}
    assert body["persona_defaults"]["chat"] == DEFAULT_PERSONAS["chat"]
    prompt = build_system_prompt("chat")
    assert DEFAULT_PERSONAS["chat"].replace("{nama}", "Revs") in prompt
    assert "{nama}" not in prompt

    r = client.post("/api/settings", json={"persona": {"chat": "  Kamu Yuna versi kalem.  "}})
    assert r.status_code == 200
    assert r.json()["persona"] == {"chat": "Kamu Yuna versi kalem.", "coding": ""}
    prompt = build_system_prompt("chat")
    assert prompt.startswith("Kamu Yuna versi kalem.")
    assert "Jangan pernah berpura-pura" in prompt  # aturan aksi tetap ikut
    assert DEFAULT_PERSONAS["coding"].replace("{nama}", "Revs") in build_system_prompt("coding")  # mode lain tidak berubah


def test_persona_reset_and_limits(client):
    from app.services.chat.prompts import DEFAULT_PERSONAS

    client.post("/api/settings", json={"persona": {"coding": "Mode coding singkat."}})
    assert store.get_persona("coding") == "Mode coding singkat."
    # Kosong atau sama persis dengan bawaan = kembali ke bawaan
    client.post("/api/settings", json={"persona": {"coding": ""}})
    assert store.get_persona("coding") == DEFAULT_PERSONAS["coding"]
    client.post("/api/settings", json={"persona": {"chat": DEFAULT_PERSONAS["chat"]}})
    assert client.get("/api/settings").json()["persona"]["chat"] == ""
    assert client.post("/api/settings", json={"persona": {"chat": "x" * 8001}}).status_code == 422
