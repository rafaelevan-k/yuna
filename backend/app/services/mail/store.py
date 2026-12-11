"""
Akun pengirim dan email terjadwal (data/mail.json, hanya di komputer ini).

Status email:
  draft      dibuat Yuna (atau di Pengaturan), belum disetujui: TIDAK akan dikirim
  scheduled  disetujui, dikirim backend saat send_at tiba
  sending    sedang dikirim (mencegah terkirim dua kali)
  sent       terkirim
  failed     gagal dikirim (error disimpan); bisa dijadwalkan ulang
  missed     backend mati terlalu lama setelah waktunya, sengaja tidak dikirim terlambat
"""
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta

from app.core.config import get_settings

MAX_RECIPIENTS = 10
SUBJECT_MAX = 200
BODY_MAX = 20_000
MAX_AHEAD = timedelta(days=366)
STATUSES = ("draft", "scheduled", "sending", "sent", "failed", "missed")
# Cukup ketat untuk menolak header injection dan alamat yang jelas salah
_ADDRESS = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")

_lock = threading.RLock()


class MailError(ValueError):
    pass


def _path():
    return get_settings().mail_path


def now() -> datetime:
    return datetime.now().astimezone()


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    account = data.get("account") if isinstance(data.get("account"), dict) else {}
    emails = [e for e in data.get("emails") or [] if isinstance(e, dict) and e.get("id") and e.get("status") in STATUSES]
    return {
        "account": {
            **{k: str(account.get(k) or "") for k in ("address", "app_password", "from_name")},
            "inbox_briefing": account.get("inbox_briefing") is not False,  # email penting di briefing pagi
            "inbox_notify": account.get("inbox_notify") is not False,  # kabari email penting yang baru masuk
        },
        "emails": emails,
        # Kabar email penting: dihitung sejak "inbox_since"; yang sudah dikabarkan dicatat di "inbox_seen"
        "inbox_since": str(data.get("inbox_since") or ""),
        "inbox_seen": {str(k): str(v) for k, v in (data.get("inbox_seen") or {}).items()}
        if isinstance(data.get("inbox_seen"), dict) else {},
    }


def _write(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ------------------------------------------------------------------ validasi
def clean_address(raw: str) -> str:
    address = (raw or "").strip().strip("<>").strip()
    if not _ADDRESS.match(address) or len(address) > 254:
        raise MailError(f"Alamat email '{raw}' tidak valid.")
    return address


def clean_recipients(raw: list[str] | str) -> list[str]:
    items = re.split(r"[,;\s]+", raw) if isinstance(raw, str) else list(raw or [])
    to = []
    for item in items:
        if item and item.strip():
            address = clean_address(item)
            if address.lower() not in (t.lower() for t in to):
                to.append(address)
    if not to:
        raise MailError("Isi minimal satu alamat email tujuan.")
    if len(to) > MAX_RECIPIENTS:
        raise MailError(f"Maksimal {MAX_RECIPIENTS} penerima.")
    return to


def clean_subject(raw: str) -> str:
    subject = " ".join((raw or "").split())
    if not subject:
        raise MailError("Subjek email wajib diisi.")
    if len(subject) > SUBJECT_MAX:
        raise MailError(f"Subjek maksimal {SUBJECT_MAX} karakter.")
    return subject


def clean_body(raw: str) -> str:
    body = (raw or "").replace("\r\n", "\n").strip()
    if not body:
        raise MailError("Isi email wajib diisi.")
    if len(body) > BODY_MAX:
        raise MailError("Isi email terlalu panjang.")
    return body


def clean_send_at(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.astimezone()
    if value <= now() + timedelta(seconds=30):
        raise MailError("Waktu kirim harus di masa depan.")
    if value > now() + MAX_AHEAD:
        raise MailError("Waktu kirim maksimal setahun dari sekarang.")
    return value.replace(microsecond=0)


# ------------------------------------------------------------------ akun
def get_account() -> dict:
    with _lock:
        return _read()["account"]


def account_ready() -> bool:
    account = get_account()
    return bool(account["address"] and account["app_password"])


def public_account() -> dict:
    """Akun tanpa password (hanya tanda sudah diisi)."""
    account = get_account()
    return {
        "address": account["address"],
        "from_name": account["from_name"],
        "password_set": bool(account["app_password"]),
        "inbox_briefing": account["inbox_briefing"],
        "inbox_notify": account["inbox_notify"],
    }


def set_account(address: str | None = None, app_password: str | None = None, from_name: str | None = None,
                inbox_briefing: bool | None = None, inbox_notify: bool | None = None) -> dict:
    with _lock:
        data = _read()
        account = data["account"]
        if inbox_notify is not None:
            if inbox_notify and not account["inbox_notify"]:
                data["inbox_since"] = ""  # baru dinyalakan: email lama tidak dikabarkan
            account["inbox_notify"] = bool(inbox_notify)
        if inbox_briefing is not None:
            account["inbox_briefing"] = bool(inbox_briefing)
        if address is not None:
            account["address"] = clean_address(address) if address.strip() else ""
        if app_password is not None:
            # Google menampilkan App Password dengan spasi ("abcd efgh ijkl mnop")
            password = "".join(app_password.split())
            if password and not re.fullmatch(r"[\x21-\x7e]{8,64}", password):
                raise MailError("App Password tidak valid.")
            account["app_password"] = password
        if from_name is not None:
            name = " ".join(from_name.split())
            if len(name) > 60 or re.search(r"[<>\"\\]", name):
                raise MailError("Nama pengirim maksimal 60 karakter, tanpa tanda < > \" \\.")
            account["from_name"] = name
        _write(data)
    return public_account()


# ------------------------------------------------------------------ email terjadwal
def _public(item: dict) -> dict:
    keys = ("id", "to", "subject", "body", "send_at", "status", "event", "created_at", "sent_at", "error", "in_reply_to", "send_asap")
    return {k: item.get(k) for k in keys}


def list_emails() -> list[dict]:
    with _lock:
        return [_public(e) for e in sorted(_read()["emails"], key=lambda e: e["send_at"])]


def get_email(email_id: str) -> dict | None:
    with _lock:
        return next((_public(e) for e in _read()["emails"] if e["id"] == email_id), None)


_MESSAGE_ID = re.compile(r"^<[^<>\s]{3,900}>$")


def add_email(to, subject: str, body: str, send_at: datetime, event: dict | None = None, status: str = "draft",
              in_reply_to: str | None = None, send_asap: bool = False) -> dict:
    """send_asap: balasan "kirim sekarang"; waktu kirimnya dimajukan ke 1 menit setelah disetujui."""
    if in_reply_to and not _MESSAGE_ID.match(in_reply_to):
        in_reply_to = None  # header rusak dari email asli: balas tanpa utas
    item = {
        "id": uuid.uuid4().hex,
        "to": clean_recipients(to),
        "subject": clean_subject(subject),
        "body": clean_body(body),
        "send_at": clean_send_at(send_at).isoformat(timespec="seconds"),
        "status": "draft",
        "event": event,
        "created_at": now().isoformat(timespec="seconds"),
        "sent_at": None,
        "error": None,
        "notified": False,
        "in_reply_to": in_reply_to,
        "send_asap": send_asap,
    }
    with _lock:
        data = _read()
        data["emails"].append(item)
        _write(data)
    if status == "scheduled":
        return approve(item["id"])
    return _public(item)


def update_email(email_id: str, *, to=None, subject=None, body=None, send_at=None) -> dict:
    """Ubah email yang belum terkirim. Email terjadwal yang diubah tetap terjadwal."""
    with _lock:
        data = _read()
        item = next((e for e in data["emails"] if e["id"] == email_id), None)
        if not item:
            raise KeyError(email_id)
        if item["status"] in ("sending", "sent"):
            raise MailError("Email ini sudah terkirim, tidak bisa diubah.")
        if to is not None:
            item["to"] = clean_recipients(to)
        if subject is not None:
            item["subject"] = clean_subject(subject)
        if body is not None:
            item["body"] = clean_body(body)
        if send_at is not None:
            item["send_at"] = clean_send_at(send_at).isoformat(timespec="seconds")
        if item["status"] in ("failed", "missed"):
            item.update(status="draft", error=None, notified=False)
        _write(data)
        return _public(item)


def approve(email_id: str) -> dict:
    """Draf → terjadwal. Butuh akun pengirim dan waktu kirim yang belum lewat."""
    if not account_ready():
        raise MailError("Akun email pengirim belum diatur. Isi dulu di Pengaturan → Email.")
    with _lock:
        data = _read()
        item = next((e for e in data["emails"] if e["id"] == email_id), None)
        if not item:
            raise KeyError(email_id)
        if item["status"] in ("sending", "sent"):
            raise MailError("Email ini sudah terkirim.")
        if item.get("send_asap"):
            item["send_at"] = (now() + timedelta(minutes=1)).replace(microsecond=0).isoformat(timespec="seconds")
        clean_send_at(datetime.fromisoformat(item["send_at"]))
        item.update(status="scheduled", error=None, notified=False)
        _write(data)
        return _public(item)


def unapprove(email_id: str) -> dict:
    """Terjadwal → draf lagi (tidak jadi dikirim otomatis)."""
    with _lock:
        data = _read()
        item = next((e for e in data["emails"] if e["id"] == email_id), None)
        if not item:
            raise KeyError(email_id)
        if item["status"] == "scheduled":
            item["status"] = "draft"
            _write(data)
        return _public(item)


def delete_email(email_id: str) -> bool:
    with _lock:
        data = _read()
        before = len(data["emails"])
        data["emails"] = [e for e in data["emails"] if e["id"] != email_id or e["status"] == "sending"]
        _write(data)
        return len(data["emails"]) < before


def take_due(at: datetime, late_limit: timedelta) -> tuple[list[dict], list[dict]]:
    """
    Email terjadwal yang waktunya sudah tiba → ditandai "sending" dan dikembalikan untuk dikirim.
    Yang terlambat lebih dari late_limit (backend mati) ditandai "missed". Return (kirim, terlewat).
    """
    due, missed = [], []
    with _lock:
        data = _read()
        for item in data["emails"]:
            if item["status"] != "scheduled":
                continue
            send_at = datetime.fromisoformat(item["send_at"])
            if send_at > at:
                continue
            if at - send_at > late_limit:
                item.update(status="missed", error="Yuna tidak menyala saat waktunya, jadi tidak dikirim terlambat.")
                missed.append(_public(item))
            else:
                item["status"] = "sending"
                due.append({**item})
        if due or missed:
            _write(data)
    return due, missed


def finish(email_id: str, error: str | None) -> None:
    with _lock:
        data = _read()
        for item in data["emails"]:
            if item["id"] == email_id:
                if error:
                    item.update(status="failed", error=error)
                else:
                    item.update(status="sent", sent_at=now().isoformat(timespec="seconds"), error=None)
                item["notified"] = False
        _write(data)


def recover_interrupted() -> None:
    """Backend mati saat mengirim: statusnya tidak pasti, jangan dikirim ulang diam-diam."""
    with _lock:
        data = _read()
        changed = False
        for item in data["emails"]:
            if item["status"] == "sending":
                item.update(status="failed", error="Pengiriman terputus. Cek folder Terkirim sebelum menjadwalkan ulang.", notified=False)
                changed = True
        if changed:
            _write(data)


# ------------------------------------------------------------------ kabar email penting
SEEN_MAX = 300


def inbox_since() -> datetime:
    """Sejak kapan email penting dikabarkan. Pertama kali: sekarang (email lama tidak ikut)."""
    with _lock:
        data = _read()
        if data["inbox_since"]:
            try:
                return datetime.fromisoformat(data["inbox_since"])
            except ValueError:
                pass
        since = now().replace(microsecond=0)
        data["inbox_since"] = since.isoformat(timespec="seconds")
        _write(data)
        return since


def take_unseen(keys: list[str]) -> list[str]:
    """Kunci email yang belum pernah dikabarkan; semuanya langsung ditandai sudah dikabarkan."""
    with _lock:
        data = _read()
        seen = data["inbox_seen"]
        fresh = [k for k in dict.fromkeys(keys) if k not in seen]
        if fresh:
            stamp = now().isoformat(timespec="seconds")
            seen.update({k: stamp for k in fresh})
            if len(seen) > SEEN_MAX:  # yang paling lama dibuang
                data["inbox_seen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-SEEN_MAX:])
            _write(data)
        return fresh


def claim_notices() -> list[dict]:
    """Email yang baru terkirim / gagal / terlewat dan belum dikabarkan Yuna Desktop."""
    with _lock:
        data = _read()
        out = []
        for item in data["emails"]:
            if item["status"] in ("sent", "failed", "missed") and not item.get("notified"):
                item["notified"] = True
                out.append(_public(item))
        if out:
            _write(data)
        return out
