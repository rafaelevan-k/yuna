"""
Kapan notifikasi juga dikirim ke HP.

Yuna Desktop mengirim "kehadiran" (berapa lama PC tidak disentuh) tiap 30 detik.
- mode "always": semua notifikasi juga ke HP
- mode "away" (bawaan): ke HP kalau Yuna Desktop tidak menyala, atau PC tidak disentuh ≥ 5 menit
- mode "off": tidak pernah

Saat Yuna Desktop menyala, dia yang mengambil notifikasi (pengingat, acara, email) dan
backend meneruskan salinannya. Saat Yuna Desktop mati, backend mengambilnya sendiri.
"""
import logging
import threading
import time
from datetime import datetime

from app.services import profile
from app.services.telegram import bot, store

logger = logging.getLogger(__name__)

AWAY_IDLE_S = 5 * 60
PRESENT_S = 90  # tanpa kabar selama ini = Yuna Desktop tidak menyala
LATE_S = 120

_presence = {"seen": 0.0, "idle": 0}
_lock = threading.Lock()


def heartbeat(idle_secs: int) -> None:
    with _lock:
        _presence.update(seen=time.monotonic(), idle=max(0, int(idle_secs)))


def desktop_present() -> bool:
    with _lock:
        return _presence["seen"] > 0 and time.monotonic() - _presence["seen"] < PRESENT_S


def user_away() -> bool:
    with _lock:
        idle = _presence["idle"]
    return not desktop_present() or idle >= AWAY_IDLE_S


def should_forward() -> bool:
    data = store.get()
    if not (data["token"] and data["chat_id"]) or data["mode"] == "off":
        return False
    return data["mode"] == "always" or user_away()


# ------------------------------------------------------------------ kalimat
def _clock(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%H.%M")
    except (TypeError, ValueError):
        return ""


def reminder_text(r: dict) -> str:
    what = (r.get("text") or "").strip() or "pengingat yang kamu minta"
    if (r.get("late_seconds") or 0) > LATE_S:
        return f"⏰ Maaf telat! Tadi jam {_clock(r.get('due_at'))} kamu minta diingatkan: {what}."
    return f"⏰ Waktunya {what}!"


def event_text(e: dict) -> str:
    where = f" di {e['location']}" if e.get("location") else ""
    minutes = e.get("minutes_left") or 1
    when = f"{minutes // 60} jam lagi" if minutes >= 60 and minutes % 60 == 0 else f"{minutes} menit lagi"
    return f"📅 {when} ({_clock(e.get('start'))}): {e.get('title') or 'acara'}{where}"


def mail_text(m: dict) -> str:
    to = ", ".join(m.get("to") or [])
    subject = m.get("subject") or ""
    if m.get("status") == "sent":
        return f"✉️ Email \"{subject}\" ke {to} sudah terkirim."
    if m.get("status") == "missed":
        return f"✉️ Email \"{subject}\" ke {to} tidak dikirim karena Yuna tidak menyala saat waktunya."
    return f"⚠️ Email \"{subject}\" ke {to} gagal dikirim: {m.get('error') or 'cek Pengaturan → Email'}."


def inbox_text(emails: list[dict]) -> str:
    lines = [f"{i}. {m.get('from_name') or m.get('from')} — {m.get('subject')}" for i, m in enumerate(emails, 1)]
    head = "📬 Email penting baru:" if len(emails) > 1 else "📬 Email penting baru dari " + (emails[0].get("from_name") or emails[0].get("from") or "") + ":"
    if len(emails) == 1:
        snippet = (emails[0].get("snippet") or "")[:200]
        body = f"{emails[0].get('subject')}\n{snippet}".strip()
        return f"{head}\n{body}\n\nBalas \"ringkas emailnya\" untuk ringkasannya."
    return head + "\n" + "\n".join(lines) + "\n\nBalas \"ringkas nomor 1\" untuk ringkasannya."


# ------------------------------------------------------------------ teruskan
def _spawn(fn) -> None:
    """Kirim di thread latar, supaya Yuna Desktop tidak menunggu Telegram (diganti di test)."""
    threading.Thread(target=fn, name="yuna-telegram-send", daemon=True).start()


def forward(lines: list[str], after=None) -> bool:
    """Salinan ke HP kalau sedang perlu. after() dipanggil setelah terkirim."""
    lines = [line for line in lines if line]
    if not lines or not should_forward():
        return False

    def run():
        if bot.send("\n\n".join(lines)) and after:
            after()

    _spawn(run)
    return True


def forward_reminders(items: list[dict]) -> None:
    forward([reminder_text(r) for r in items])


def forward_events(items: list[dict]) -> None:
    forward([event_text(e) for e in items])


def forward_mail(items: list[dict]) -> None:
    forward([mail_text(m) for m in items])


def forward_inbox(emails: list[dict], uids: list[str]) -> None:
    if not emails:
        return
    from app.services.mail import reading

    forward([inbox_text(emails)], after=lambda: reading.remember_listing(bot.SESSION, uids))  # "ringkas emailnya" dari HP


def deliver_when_absent() -> None:
    """Yuna Desktop tidak menyala: backend sendiri yang mengambil notifikasi dan mengirimnya ke HP."""
    data = store.get()
    if not (data["token"] and data["chat_id"]) or data["mode"] == "off" or desktop_present():
        return
    from app.services.reminders import claim_due

    forward_reminders(claim_due())
    try:
        from app.services.gcal.assistant import due_notices

        forward_events(due_notices())
    except Exception as e:
        logger.info("Acara kalender untuk Telegram tidak terbaca: %s", e)
    from app.services.mail import inbox, store as mail_store

    forward_mail(mail_store.claim_notices())
    try:
        found = inbox.new_important()
        forward_inbox([m.public() for m in found], [m.uid for m in found])
    except Exception as e:
        logger.info("Kotak masuk untuk Telegram tidak terbaca: %s", e)
