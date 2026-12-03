"""
Pengaturan model, API key, dan base URL Yuna.

Disimpan di data/settings.json (folder data/ di-ignore git), jadi API key
tetap di PC dan tidak pernah dikirim balik utuh ke frontend.
Fallback API key: env var per provider (lihat services/llm/presets.py).
"""
import copy
import ipaddress
import json
import os
import re
import threading
from urllib.parse import urlparse

from app.core.config import get_settings
from app.services.chat.prompts import DEFAULT_PERSONAS
from app.services.llm.presets import PRESETS
from app.services.tts import aivis
from app.services.tts.engines import DEFAULT_TTS, TTS_ENGINES

DEFAULTS = {
    # Satu model untuk semua mode (chat & coding)
    "model": {"provider": "anthropic", "model": PRESETS["anthropic"]["default_model"]},
    "providers": {},  # {provider_id: {"api_key": "...", "base_url": "...", "context_tokens": 0}}
    "tts": dict(DEFAULT_TTS),  # {"engine": "edge", "voice": "id-ID-GadisNeural"}
    "auto_compact": True,  # ringkas riwayat panjang otomatis
    "persona": {"chat": "", "coding": ""},  # "" = pakai persona bawaan (prompts.py)
}

_lock = threading.Lock()


MIN_CONTEXT_TOKENS = 2_048
MAX_CONTEXT_TOKENS = 2_000_000
MAX_PERSONA_CHARS = 8_000


class SettingsError(ValueError):
    pass


def _empty_provider() -> dict:
    return {"api_key": "", "base_url": "", "context_tokens": 0}


# ---------------------------------------------------------------- load/save
def _load() -> dict:
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(get_settings().settings_path, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return data

    # Format lama menyimpan model per mode ("chat"/"coding"): pakai model chat
    m = saved.get("model") or saved.get("chat") or {}
    if m.get("provider") in PRESETS:
        data["model"]["provider"] = m["provider"]
    if isinstance(m.get("model"), str) and m["model"]:
        data["model"]["model"] = m["model"]

    for pid, cfg in (saved.get("providers") or {}).items():
        if pid in PRESETS and isinstance(cfg, dict):
            data["providers"][pid] = {
                "api_key": cfg.get("api_key", "") or "",
                "base_url": cfg.get("base_url", "") or "",
                "context_tokens": int(cfg.get("context_tokens") or 0),  # 0 = pakai default preset
            }
    # Migrasi format lama: {"keys": {"anthropic": "...", "openai": "..."}}
    for pid, key in (saved.get("keys") or {}).items():
        if pid in PRESETS and key and not data["providers"].get(pid, {}).get("api_key"):
            data["providers"].setdefault(pid, _empty_provider())["api_key"] = key
    if isinstance(saved.get("auto_compact"), bool):
        data["auto_compact"] = saved["auto_compact"]
    for mode, text in (saved.get("persona") or {}).items():
        if mode in DEFAULT_PERSONAS and isinstance(text, str):
            data["persona"][mode] = text[:MAX_PERSONA_CHARS]
    tts = saved.get("tts") or {}
    if tts.get("engine") in TTS_ENGINES:
        data["tts"]["engine"] = tts["engine"]
        data["tts"]["voice"] = tts.get("voice") or TTS_ENGINES[tts["engine"]]["default_voice"]
    return data


def _save(data: dict) -> None:
    path = get_settings().settings_path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: data[k] for k in ("model", "providers", "tts", "auto_compact", "persona")}, f, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- validation
def _is_local_host(host: str) -> bool:
    if host in ("localhost",) or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_base_url(url: str) -> str:
    """API key ikut terkirim ke base URL, jadi wajib https (kecuali localhost)."""
    url = url.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SettingsError(f"Base URL tidak valid: {url!r}")
    if parsed.scheme == "http" and not _is_local_host(parsed.hostname):
        raise SettingsError("Base URL harus https:// (http:// hanya boleh untuk localhost).")
    return url


# ---------------------------------------------------------------- getters
def get_provider_config(provider: str) -> dict:
    """{'kind', 'api_key', 'base_url', 'label', 'needs_key', 'context_tokens', 'stream_usage'} siap pakai."""
    if provider not in PRESETS:
        raise SettingsError(f"Provider '{provider}' tidak dikenal.")
    preset = PRESETS[provider]
    saved = _load()["providers"].get(provider, {})
    env_key = os.environ.get(preset["env_key"], "") if preset["env_key"] else ""
    return {
        "kind": preset["kind"],
        "label": preset["label"],
        "needs_key": preset["needs_key"],
        "api_key": saved.get("api_key") or env_key,
        "base_url": saved.get("base_url") or preset["base_url"],
        "context_tokens": saved.get("context_tokens") or preset["context_tokens"],
        "stream_usage": preset.get("stream_usage", False),
        "extra_body": preset.get("extra_body", {}),
    }


def get_api_key(provider: str) -> str:
    return get_provider_config(provider)["api_key"]


def is_auto_compact() -> bool:
    return bool(_load()["auto_compact"])


def get_tts_config() -> dict:
    """{'engine': ..., 'voice': ...}"""
    return dict(_load()["tts"])


def get_persona(mode: str) -> str:
    """Persona Yuna untuk mode ini: buatan Revs dari Pengaturan, atau bawaan kalau kosong."""
    mode = mode if mode in DEFAULT_PERSONAS else "chat"
    return _load()["persona"][mode].strip() or DEFAULT_PERSONAS[mode]


def get_model_config() -> dict:
    """{'provider': ..., 'model': ...} yang dipakai untuk semua mode."""
    return dict(_load()["model"])


def _mask(key: str) -> str:
    if not key:
        return ""
    return f"{key[:7]}…{key[-4:]}" if len(key) > 14 else "••••"


def public_settings() -> dict:
    """Versi aman untuk frontend: key hanya ditampilkan tersamar."""
    data = _load()
    providers = {}
    for pid, preset in PRESETS.items():
        saved = data["providers"].get(pid, {})
        env = os.environ.get(preset["env_key"], "") if preset["env_key"] else ""
        key = saved.get("api_key") or env
        providers[pid] = {
            "label": preset["label"],
            "kind": preset["kind"],
            "needs_key": preset["needs_key"],
            "models": preset["models"],
            "default_model": preset["default_model"],
            "default_base_url": preset["base_url"],
            "base_url": saved.get("base_url", ""),  # kosong = pakai default
            "default_context_tokens": preset["context_tokens"],
            "context_tokens": saved.get("context_tokens") or 0,  # 0 = pakai default
            "key_configured": bool(key),
            "key_source": "saved" if saved.get("api_key") else ("env" if env else None),
            "key_masked": _mask(key),
            "env_key": preset["env_key"],
        }
    tts_engines = {
        eid: {"label": e["label"], "voices": e["voices"], "default_voice": e["default_voice"], "note": e["note"]}
        for eid, e in TTS_ENGINES.items()
    }
    # Suara AivisSpeech dibaca langsung dari aplikasinya (bisa berubah kalau model ditambah)
    aivis_voices = aivis.list_voices()
    tts_engines["aivis"].update(
        available=aivis_voices is not None,
        voices=[v for v, _ in aivis_voices or []],
        voice_labels=dict(aivis_voices or []),
    )
    return {
        "model": data["model"],
        "auto_compact": data["auto_compact"],
        "providers": providers,
        "tts": data["tts"],
        "tts_engines": tts_engines,
        # "" = memakai bawaan; persona_defaults dipakai untuk isi awal dan tombol "Kembalikan"
        "persona": data["persona"],
        "persona_defaults": DEFAULT_PERSONAS,
    }


# ---------------------------------------------------------------- update
def update_settings(patch: dict) -> dict:
    """
    patch contoh:
    {"model": {"provider": "deepseek", "model": "deepseek-flash"},
     "providers": {"deepseek": {"api_key": "sk-...", "base_url": ""}},
     "clear_keys": ["openai"]}
    api_key kosong/None = tidak diubah. base_url "" = kembali ke default.
    """
    with _lock:
        data = _load()

        for pid, cfg in (patch.get("providers") or {}).items():
            if pid not in PRESETS:
                raise SettingsError(f"Provider '{pid}' tidak dikenal.")
            entry = data["providers"].setdefault(pid, _empty_provider())
            key = cfg.get("api_key")
            if isinstance(key, str) and key.strip():
                entry["api_key"] = key.strip()
            if "base_url" in cfg and cfg["base_url"] is not None:
                url = cfg["base_url"].strip()
                entry["base_url"] = validate_base_url(url) if url else ""
            if "context_tokens" in cfg and cfg["context_tokens"] is not None:
                n = int(cfg["context_tokens"])
                if n and not MIN_CONTEXT_TOKENS <= n <= MAX_CONTEXT_TOKENS:
                    raise SettingsError(
                        f"Batas konteks harus antara {MIN_CONTEXT_TOKENS:,} dan {MAX_CONTEXT_TOKENS:,} token."
                    )
                entry["context_tokens"] = n  # 0 = kembali ke default

        for pid in patch.get("clear_keys") or []:
            if pid in data["providers"]:
                data["providers"][pid]["api_key"] = ""

        m = patch.get("model") or {}
        if m.get("provider"):
            if m["provider"] not in PRESETS:
                raise SettingsError(f"Provider '{m['provider']}' tidak dikenal.")
            data["model"]["provider"] = m["provider"]
        if isinstance(m.get("model"), str) and m["model"].strip():
            data["model"]["model"] = m["model"].strip()

        if isinstance(patch.get("auto_compact"), bool):
            data["auto_compact"] = patch["auto_compact"]

        for mode, text in (patch.get("persona") or {}).items():
            if mode not in DEFAULT_PERSONAS:
                raise SettingsError(f"Mode persona '{mode}' tidak dikenal.")
            if text is None:
                continue
            text = text.strip()
            if len(text) > MAX_PERSONA_CHARS:
                raise SettingsError(f"Persona terlalu panjang (maksimal {MAX_PERSONA_CHARS:,} karakter).")
            # Sama dengan bawaan → simpan kosong, supaya ikut kalau bawaannya diperbarui
            data["persona"][mode] = "" if text == DEFAULT_PERSONAS[mode] else text

        tts = patch.get("tts") or {}
        if tts.get("engine"):
            if tts["engine"] not in TTS_ENGINES:
                raise SettingsError(f"Engine TTS '{tts['engine']}' tidak dikenal.")
            if tts["engine"] != data["tts"]["engine"]:
                data["tts"] = {"engine": tts["engine"], "voice": TTS_ENGINES[tts["engine"]]["default_voice"]}
        if tts.get("voice") and data["tts"]["engine"] == "aivis":
            # style id AivisSpeech: angka; daftarnya dinamis jadi cukup cek formatnya
            if not re.fullmatch(r"\d{1,12}", tts["voice"]):
                raise SettingsError(f"Suara '{tts['voice']}' tidak valid.")
            data["tts"]["voice"] = tts["voice"]
        elif tts.get("voice"):
            if tts["voice"] not in TTS_ENGINES[data["tts"]["engine"]]["voices"]:
                raise SettingsError(f"Suara '{tts['voice']}' tidak tersedia.")
            data["tts"]["voice"] = tts["voice"]

        if not data["model"]["model"]:
            raise SettingsError("Nama model belum diisi.")
        pid = data["model"]["provider"]
        if pid == "custom" and not data["providers"].get(pid, {}).get("base_url"):
            raise SettingsError("Provider Custom butuh Base URL.")

        _save(data)
    return public_settings()
