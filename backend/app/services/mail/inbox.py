"""
Membaca kotak masuk Gmail lewat IMAP, dengan App Password yang sama dengan pengirim email.

Hanya membaca: folder dibuka read-only dan pesan diambil dengan BODY.PEEK, jadi status
"belum dibaca" di Gmail tidak berubah. Pencarian memakai sintaks Gmail (X-GM-RAW), mis.
"is:unread category:primary newer_than:2d", supaya promosi dan sosial tidak ikut.
"""
import email
import html
import imaplib
import re
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from app.core.config import get_settings
from app.services.mail import store
from app.services.mail.store import MailError

TIMEOUT = 20
MAX_FETCH = 10
PEEK_BYTES = 60_000  # cukup untuk header + isi teks; lampiran besar tidak ikut diunduh
BODY_MAX = 8_000


@dataclass(frozen=True)
class Message:
    uid: str
    sender_name: str
    sender: str
    subject: str
    date: datetime | None
    snippet: str
    body: str
    message_id: str
    important: bool

    def public(self) -> dict:
        return {
            "uid": self.uid,
            "from_name": self.sender_name,
            "from": self.sender,
            "subject": self.subject,
            "date": self.date.isoformat(timespec="minutes") if self.date else None,
            "snippet": self.snippet,
            "important": self.important,
        }

    @property
    def who(self) -> str:
        return self.sender_name or self.sender


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return " ".join(str(make_header(decode_header(value))).split())
    except Exception:
        return " ".join(value.split())


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", raw)
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


def body_text(msg: email.message.Message) -> str:
    """Isi email sebagai teks biasa (text/plain kalau ada, selain itu HTML yang dibersihkan)."""
    plain, rich = [], []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except (LookupError, ValueError):
            continue
        if part.get_content_type() == "text/plain":
            plain.append(text)
        elif part.get_content_type() == "text/html":
            rich.append(_html_to_text(text))
    text = "\n".join(plain).strip() or "\n".join(rich)  # bagian teks kosong: pakai versi HTML
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:BODY_MAX]


def parse_message(uid: str, raw: bytes, labels: str = "") -> Message:
    msg = email.message_from_bytes(raw)
    name, address = parseaddr(_decode(msg.get("From")))
    try:
        date = parsedate_to_datetime(msg.get("Date")).astimezone() if msg.get("Date") else None
    except (TypeError, ValueError):
        date = None
    body = body_text(msg)
    return Message(
        uid=uid,
        sender_name=name.strip().strip('"'),
        sender=address.strip(),
        subject=_decode(msg.get("Subject")) or "(tanpa subjek)",
        date=date,
        snippet=" ".join(body.split())[:200],
        body=body,
        message_id=(msg.get("Message-ID") or "").strip(),
        important="\\Important" in labels,
    )


# ------------------------------------------------------------------ IMAP
def _connect() -> imaplib.IMAP4_SSL:
    """Login IMAP (dipisah supaya bisa diganti di test)."""
    account = store.get_account()
    if not account["address"] or not account["app_password"]:
        raise MailError("Akun Gmail belum diatur. Isi dulu di Pengaturan → Email.")
    settings = get_settings()
    try:
        conn = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port, timeout=TIMEOUT)
    except (OSError, socket.timeout):
        raise MailError("Gmail tidak bisa dihubungi. Cek koneksi internet.")
    try:
        conn.login(account["address"], account["app_password"])
    except imaplib.IMAP4.error:
        try:
            conn.logout()
        except Exception:
            pass
        raise MailError("Login ke Gmail gagal. Cek alamat email dan App Password di Pengaturan → Email.")
    return conn


_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_UID = re.compile(rb"UID (\d+)")
_LABELS = re.compile(rb"X-GM-LABELS \((.*?)\)")


def _fetch(conn, uids: list[str]) -> list[Message]:
    status, data = conn.uid("FETCH", ",".join(uids), f"(UID X-GM-LABELS BODY.PEEK[]<0.{PEEK_BYTES}>)")
    if status != "OK":
        raise MailError("Email tidak bisa diambil dari Gmail.")
    messages = []
    for part in data:
        if not isinstance(part, tuple):
            continue
        head, raw = part
        uid = _UID.search(head)
        labels = _LABELS.search(head)
        if uid:
            messages.append(parse_message(uid.group(1).decode(), raw, labels.group(1).decode(errors="replace") if labels else ""))
    return messages


def get(uid: str) -> Message | None:
    """Satu email berdasarkan UID-nya di INBOX (tanpa menandainya sudah dibaca)."""
    if not uid.isdigit():
        return None
    conn = _connect()
    try:
        if conn.select("INBOX", readonly=True)[0] != "OK":
            raise MailError("Kotak masuk Gmail tidak bisa dibuka.")
        found = _fetch(conn, [uid])
    except (imaplib.IMAP4.error, OSError) as e:
        raise MailError(f"Gmail error: {e}")
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    return found[0] if found else None


def search(query: str, limit: int = MAX_FETCH) -> list[Message]:
    """Email terbaru yang cocok dengan pencarian Gmail, terbaru dulu."""
    query = query.replace('"', "").replace("\\", "")
    conn = _connect()
    try:
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise MailError("Kotak masuk Gmail tidak bisa dibuka.")
        status, data = conn.uid("SEARCH", "X-GM-RAW", f'"{query}"')
        if status != "OK":
            raise MailError("Pencarian di Gmail gagal.")
        uids = [u.decode() for u in (data[0] or b"").split()[-limit:]]
        messages = _fetch(conn, uids) if uids else []
    except (imaplib.IMAP4.error, OSError) as e:
        raise MailError(f"Gmail error: {e}")
    finally:
        try:
            conn.logout()
        except Exception:
            pass
    messages.sort(key=lambda m: m.date or _EPOCH, reverse=True)
    return messages


def build_query(*, sender: str = "", days: int = 2, unread: bool = True, primary: bool = True) -> str:
    """Sintaks pencarian Gmail dari bagian-bagian yang sudah dibersihkan."""
    parts = []
    if unread:
        parts.append("is:unread")
    if primary:
        parts.append("category:primary")
    if days:
        parts.append(f"newer_than:{int(days)}d")
    sender = re.sub(r"[^\w.@+-]", "", sender)[:60]
    if sender:
        parts.append(f"from:{sender}")
    return " ".join(parts) or "in:inbox"


def unread(days: int = 2, sender: str = "", limit: int = MAX_FETCH) -> list[Message]:
    return search(build_query(sender=sender, days=days), limit)


def briefing_items(limit: int = 3) -> tuple[list[dict], int]:
    """(email utama belum dibaca sejak kemarin, yang penting dulu; jumlah semuanya) untuk briefing pagi."""
    account = store.get_account()
    if not (account["address"] and account["app_password"] and account["inbox_briefing"]):
        return [], 0
    messages = unread(days=1)
    messages.sort(key=lambda m: not m.important)  # stabil: urutan waktu tetap di tiap kelompok
    return [{"from": m.who, "subject": m.subject, "important": m.important} for m in messages[:limit]], len(messages)


# ------------------------------------------------------------------ kabar email penting baru
CHECK_S = 120  # Gmail dicek paling sering sekali per 2 menit, berapa pun Yuna Desktop bertanya
_last_check: float | None = None  # None = belum pernah dicek (monotonic() bisa kecil di mesin yang baru menyala)


def reset_check() -> None:
    global _last_check
    _last_check = None


def new_important(force: bool = False) -> list[Message]:
    """
    Email utama yang penting, belum dibaca, masuk sejak kabar dinyalakan, dan belum pernah
    dikabarkan. Masing-masing hanya dikembalikan sekali.
    """
    global _last_check
    account = store.get_account()
    if not (account["address"] and account["app_password"] and account["inbox_notify"]):
        return []
    now = time.monotonic()
    if not force and _last_check is not None and now - _last_check < CHECK_S:
        return []
    _last_check = now
    since = store.inbox_since()
    found = [m for m in search("is:unread is:important category:primary newer_than:1d", limit=10)
             if m.important and (m.date is None or m.date >= since)]
    fresh = set(store.take_unseen([m.message_id or f"uid:{m.uid}" for m in found]))
    return [m for m in found if (m.message_id or f"uid:{m.uid}") in fresh]
