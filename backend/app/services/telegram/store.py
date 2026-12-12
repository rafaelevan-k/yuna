"""
Bot Telegram (data/telegram.json, hanya di komputer ini): token bot, chat HP yang sudah
dipasangkan, kapan notifikasi dikirim, dan posisi pembacaan pesan masuk.
"""
import json
import os
import re
import secrets
import threading
import time

from app.core.config import get_settings

MODES = ("away", "always", "off")  # away: hanya saat Yuna Desktop mati / PC tidak disentuh
PAIR_S = 10 * 60
_TOKEN = re.compile(r"^\d{5,15}:[A-Za-z0-9_-]{30,60}$")

_lock = threading.RLock()
_pairing: dict = {"code": "", "expires": 0.0}


class TelegramError(RuntimeError):
    pass


def _path():
    return get_settings().telegram_path


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    chat_id = data.get("chat_id")
    return {
        "token": str(data.get("token") or ""),
        "bot_username": str(data.get("bot_username") or ""),
        "chat_id": chat_id if isinstance(chat_id, int) else None,
        "chat_name": str(data.get("chat_name") or ""),
        "mode": data.get("mode") if data.get("mode") in MODES else "away",
        "offset": data.get("offset") if isinstance(data.get("offset"), int) else 0,
    }


def _write(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def get() -> dict:
    with _lock:
        return _read()


def update(**changes) -> dict:
    with _lock:
        data = _read()
        data.update(changes)
        _write(data)
        return data


def check_token(token: str) -> str:
    token = token.strip()
    if not _TOKEN.match(token):
        raise TelegramError("Token bot tidak valid. Bentuknya seperti 123456789:AA... dari @BotFather.")
    return token


def paired() -> bool:
    data = get()
    return bool(data["token"] and data["chat_id"])


def set_mode(mode: str) -> None:
    if mode not in MODES:
        raise TelegramError("Pilihan notifikasi tidak valid.")
    update(mode=mode)


# ------------------------------------------------------------------ kode pemasangan
def new_pairing_code() -> str:
    code = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")  # aman untuk link t.me/...?start=
    with _lock:
        _pairing.update(code=code, expires=time.monotonic() + PAIR_S)
    return code


def take_pairing_code(code: str) -> bool:
    """Kode cocok dan belum kedaluwarsa → True, dan kodenya tidak bisa dipakai lagi."""
    with _lock:
        ok = bool(_pairing["code"]) and secrets.compare_digest(code, _pairing["code"]) and time.monotonic() < _pairing["expires"]
        if ok:
            _pairing.update(code="", expires=0.0)
        return ok


def pairing_active() -> bool:
    with _lock:
        return bool(_pairing["code"]) and time.monotonic() < _pairing["expires"]


def clear_pairing() -> None:
    with _lock:
        _pairing.update(code="", expires=0.0)


def public() -> dict:
    data = get()
    return {
        "token_set": bool(data["token"]),
        "bot_username": data["bot_username"],
        "paired": bool(data["token"] and data["chat_id"]),
        "chat_name": data["chat_name"],
        "mode": data["mode"],
        "pairing": pairing_active(),
    }
