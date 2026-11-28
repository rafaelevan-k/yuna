"""
Pengaturan model, API key, dan base URL Yuna.

Disimpan di data/settings.json (folder data/ di-ignore git), jadi API key
tetap di PC dan tidak pernah dikirim balik utuh ke frontend.
Fallback API key: env var per provider (lihat provider_presets.py).
"""
import copy
import ipaddress
import json
import os
import threading
from urllib.parse import urlparse

from ai_core.provider_presets import PRESETS

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(BASE_DIR, "data", "settings.json")

MODES = ("chat", "coding")

DEFAULTS = {
    "chat": {"provider": "anthropic", "model": PRESETS["anthropic"]["default_model"]},
    "coding": {"provider": "anthropic", "model": PRESETS["anthropic"]["default_model"]},
    "providers": {},  # {provider_id: {"api_key": "...", "base_url": "..."}}
}

_lock = threading.Lock()


class SettingsError(ValueError):
    pass


# ---------------------------------------------------------------- load/save
def _load() -> dict:
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return data

    for mode in MODES:
        m = saved.get(mode) or {}
        if m.get("provider") in PRESETS:
            data[mode]["provider"] = m["provider"]
        if isinstance(m.get("model"), str):
            data[mode]["model"] = m["model"]

    for pid, cfg in (saved.get("providers") or {}).items():
        if pid in PRESETS and isinstance(cfg, dict):
            data["providers"][pid] = {
                "api_key": cfg.get("api_key", "") or "",
                "base_url": cfg.get("base_url", "") or "",
            }
    # Migrasi format lama: {"keys": {"anthropic": "...", "openai": "..."}}
    for pid, key in (saved.get("keys") or {}).items():
        if pid in PRESETS and key and not data["providers"].get(pid, {}).get("api_key"):
            data["providers"].setdefault(pid, {"api_key": "", "base_url": ""})["api_key"] = key
    return data


def _save(data: dict) -> None:
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: data[k] for k in ("chat", "coding", "providers")}, f, indent=2)
    os.replace(tmp, SETTINGS_PATH)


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
    """{'kind', 'api_key', 'base_url', 'label', 'needs_key'} siap pakai."""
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
    }


def get_api_key(provider: str) -> str:
    return get_provider_config(provider)["api_key"]


def get_mode_config(mode: str) -> dict:
    """{'provider': ..., 'model': ...} untuk mode chat/coding."""
    return dict(_load()[mode if mode in MODES else "chat"])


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
            "key_configured": bool(key),
            "key_source": "saved" if saved.get("api_key") else ("env" if env else None),
            "key_masked": _mask(key),
            "env_key": preset["env_key"],
        }
    return {"chat": data["chat"], "coding": data["coding"], "providers": providers}


# ---------------------------------------------------------------- update
def update_settings(patch: dict) -> dict:
    """
    patch contoh:
    {"chat": {"provider": "deepseek", "model": "deepseek-flash"},
     "providers": {"deepseek": {"api_key": "sk-...", "base_url": ""}},
     "clear_keys": ["openai"]}
    api_key kosong/None = tidak diubah. base_url "" = kembali ke default.
    """
    with _lock:
        data = _load()

        for pid, cfg in (patch.get("providers") or {}).items():
            if pid not in PRESETS:
                raise SettingsError(f"Provider '{pid}' tidak dikenal.")
            entry = data["providers"].setdefault(pid, {"api_key": "", "base_url": ""})
            key = cfg.get("api_key")
            if isinstance(key, str) and key.strip():
                entry["api_key"] = key.strip()
            if "base_url" in cfg and cfg["base_url"] is not None:
                url = cfg["base_url"].strip()
                entry["base_url"] = validate_base_url(url) if url else ""

        for pid in patch.get("clear_keys") or []:
            if pid in data["providers"]:
                data["providers"][pid]["api_key"] = ""

        for mode in MODES:
            m = patch.get(mode) or {}
            if m.get("provider"):
                if m["provider"] not in PRESETS:
                    raise SettingsError(f"Provider '{m['provider']}' tidak dikenal.")
                data[mode]["provider"] = m["provider"]
            if isinstance(m.get("model"), str) and m["model"].strip():
                data[mode]["model"] = m["model"].strip()

        for mode in MODES:
            if not data[mode]["model"]:
                raise SettingsError(f"Model untuk mode {mode} belum diisi.")
        for mode in MODES:
            pid = data[mode]["provider"]
            if pid == "custom" and not data["providers"].get(pid, {}).get("base_url"):
                raise SettingsError("Provider Custom butuh Base URL.")

        _save(data)
    return public_settings()
