"""
Penyimpanan pengingat (data/reminders.json).

Pengingat yang jatuh tempo "diambil" oleh Yuna Desktop lewat claim_due(): pengingat sekali jalan
langsung dihapus, pengingat berulang dimajukan ke jadwal berikutnya. Jadi satu pengingat hanya
diucapkan sekali, juga kalau desktop sempat mati lalu baru mengambilnya belakangan.
"""
import json
import os
import threading
import uuid
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.services.profile import who

MAX_ACTIVE = 200
TEXT_MAX = 200

_lock = threading.Lock()


class ReminderError(ValueError):
    pass


def _path():
    return get_settings().reminders_path


def _now() -> datetime:
    return datetime.now().astimezone()


def _read() -> list[dict]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict) and "id" in r and "due_at" in r] if isinstance(data, list) else []


def _write(items: list[dict]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _due(item: dict) -> datetime:
    return datetime.fromisoformat(item["due_at"])


def list_reminders() -> list[dict]:
    with _lock:
        return sorted(_read(), key=_due)


def add_reminder(text: str, due_at: datetime, repeat_minutes: int | None = None) -> dict:
    text = " ".join((text or "").split())[:TEXT_MAX]
    if due_at.tzinfo is None:
        due_at = due_at.astimezone()
    if repeat_minutes is not None and repeat_minutes < 1:
        raise ReminderError("Interval pengingat minimal 1 menit.")
    item = {
        "id": uuid.uuid4().hex,
        "text": text,
        "due_at": due_at.isoformat(timespec="seconds"),
        "repeat_minutes": repeat_minutes,
        "created_at": _now().isoformat(timespec="seconds"),
    }
    with _lock:
        items = _read()
        if len(items) >= MAX_ACTIVE:
            raise ReminderError(f"Sudah ada {MAX_ACTIVE} pengingat aktif. Hapus beberapa dulu ya, {who()}.")
        _write([*items, item])
    return item


def delete_reminder(reminder_id: str) -> dict | None:
    with _lock:
        items = _read()
        found = next((r for r in items if r["id"] == reminder_id), None)
        if found:
            _write([r for r in items if r["id"] != reminder_id])
        return found


def clear_reminders() -> int:
    with _lock:
        n = len(_read())
        _write([])
        return n


def claim_due(now: datetime | None = None) -> list[dict]:
    """Pengingat yang sudah waktunya (paling awal dulu). Masing-masing hanya dikembalikan sekali."""
    now = now or _now()
    fired: list[dict] = []
    with _lock:
        items = _read()
        keep = []
        for item in items:
            due = _due(item)
            if due > now:
                keep.append(item)
                continue
            fired.append({**item, "late_seconds": int((now - due).total_seconds())})
            if repeat := item.get("repeat_minutes"):
                step = timedelta(minutes=repeat)
                # Lewati jadwal yang terlewat (mis. PC tidur), cukup diingatkan sekali
                missed = int((now - due) / step) + 1
                keep.append({**item, "due_at": (due + step * missed).isoformat(timespec="seconds")})
        if fired:
            _write(keep)
    return sorted(fired, key=_due)
