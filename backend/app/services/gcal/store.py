"""
Sambungan Google Calendar (data/calendar.json, hanya di komputer ini): OAuth client milik pengguna,
refresh token, akun yang tersambung, setelan pengingat, dan acara yang sudah diingatkan.
"""
import json
import os
import re
import threading
from datetime import datetime, timedelta

from app.core.config import get_settings

REMIND_CHOICES = (0, 5, 10, 15, 30, 60)  # menit sebelum acara; 0 = tidak usah
DEFAULT_REMIND = 10

_lock = threading.RLock()


class CalendarError(RuntimeError):
    pass


def _path():
    return get_settings().calendar_path


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    remind = data.get("remind_minutes")
    notified = data.get("notified") if isinstance(data.get("notified"), dict) else {}
    return {
        "client_id": str(data.get("client_id") or ""),
        "client_secret": str(data.get("client_secret") or ""),
        "refresh_token": str(data.get("refresh_token") or ""),
        "account": str(data.get("account") or ""),
        "remind_minutes": remind if remind in REMIND_CHOICES else DEFAULT_REMIND,
        "notified": {str(k): str(v) for k, v in notified.items()},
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


def connected() -> bool:
    data = get()
    return bool(data["refresh_token"] and data["client_id"])


def set_client(client_id: str, client_secret: str | None) -> None:
    client_id = client_id.strip()
    if not re.fullmatch(r"[\w.-]+\.apps\.googleusercontent\.com", client_id):
        raise CalendarError("Client ID tidak valid. Bentuknya seperti 1234-abc.apps.googleusercontent.com.")
    changes = {"client_id": client_id}
    if client_secret is not None and client_secret.strip():
        secret = client_secret.strip()
        if not re.fullmatch(r"[\w-]{10,100}", secret):
            raise CalendarError("Client secret tidak valid.")
        changes["client_secret"] = secret
    with _lock:
        data = _read()
        if data["client_id"] and data["client_id"] != client_id:
            # Client lain: token lama tidak berlaku untuknya
            changes.update(refresh_token="", account="")
        data.update(changes)
        _write(data)


def set_remind_minutes(minutes: int) -> None:
    if minutes not in REMIND_CHOICES:
        raise CalendarError("Pilihan pengingat tidak valid.")
    update(remind_minutes=minutes)


def mark_notified(key: str, start: datetime) -> bool:
    """Tandai acara sudah diingatkan. False kalau sudah pernah. Catatan lama (> 2 hari) dibuang."""
    with _lock:
        data = _read()
        if key in data["notified"]:
            return False
        cutoff = datetime.now().astimezone() - timedelta(days=2)
        kept = {}
        for k, v in data["notified"].items():
            try:
                if datetime.fromisoformat(v) >= cutoff:
                    kept[k] = v
            except ValueError:
                pass
        kept[key] = start.isoformat(timespec="minutes")
        data["notified"] = kept
        _write(data)
        return True


def public() -> dict:
    data = get()
    return {
        "client_id": data["client_id"],
        "secret_set": bool(data["client_secret"]),
        "connected": bool(data["refresh_token"] and data["client_id"]),
        "account": data["account"],
        "remind_minutes": data["remind_minutes"],
    }
