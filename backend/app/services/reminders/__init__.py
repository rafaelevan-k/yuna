"""
Pengingat: "ingatkan aku meeting jam 3", "ingetin tiap 50 menit buat istirahat".

Perintahnya dijawab langsung oleh sistem (tanpa model AI), lalu Yuna Desktop mengambil
pengingat yang jatuh tempo lewat POST /api/reminders/claim dan mengucapkannya.
"""
import re
from datetime import datetime

from app.services.profile import who
from app.services.reminders.parse import ReminderRequest, is_reminder_command, parse_reminder
from app.services.reminders.store import (
    ReminderError,
    add_reminder,
    claim_due,
    clear_reminders,
    delete_reminder,
    list_reminders,
)

_DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

_LIST = re.compile(
    r"^\s*(?:(?:yuna|tolong|coba)[\s,]+)*(?:"
    r"(?:lihat|cek|tampilkan|daftar|list)\s+(?:semua\s+)?(?:pengingat|reminder)\w*"
    r"|(?:ada\s+)?(?:pengingat|reminder)\w*\s+(?:aku\s+|ku\s+)?(?:apa\s+(?:saja|aja)|apa|ada\s+apa(?:\s+(?:saja|aja))?)"
    r"|(?:ada\s+)?(?:pengingat|reminder)\s+apa\s+(?:saja|aja)"
    r")\b",
    re.IGNORECASE,
)
_CANCEL = re.compile(
    r"^\s*(?:(?:yuna|tolong|coba)[\s,]+)*(?:hapus|batalkan|batalin|cancel|matikan|matiin|stop|hentikan|udahan)\s+"
    r"(semua\s+)?(?:pengingat|reminder)(?:nya|ku)?(\s+semua(?:nya)?)?\b(.*)$",
    re.IGNORECASE | re.DOTALL,
)


def describe_time(due: datetime, now: datetime | None = None) -> str:
    """'jam 15.00', 'besok jam 09.00', 'Senin 14 Des jam 08.00'."""
    now = now or datetime.now().astimezone()
    clock = f"jam {due:%H.%M}"
    days = (due.date() - now.date()).days
    if days == 0:
        return clock
    if days == 1:
        return f"besok {clock}"
    if days == 2:
        return f"lusa {clock}"
    year = f" {due.year}" if due.year != now.year else ""
    return f"{_DAYS[due.weekday()]} {due.day} {_MONTHS[due.month - 1]}{year} {clock}"


def describe_interval(minutes: int) -> str:
    if minutes % 1440 == 0:
        return f"{minutes // 1440} hari" if minutes > 1440 else "hari"
    if minutes % 60 == 0:
        return f"{minutes // 60} jam" if minutes > 60 else "jam"
    return f"{minutes} menit"


def _when(item: dict, now: datetime) -> str:
    due = datetime.fromisoformat(item["due_at"])
    text = describe_time(due, now)
    if repeat := item.get("repeat_minutes"):
        text = f"tiap {describe_interval(repeat)}, berikutnya {text}"
    return text


def _quote(text: str) -> str:
    return f'"{text}"' if text else "(tanpa catatan)"


def _list_reply(now: datetime) -> str:
    items = list_reminders()
    if not items:
        return f"Belum ada pengingat, {who()}. Bilang aja \"ingatkan aku ... jam ...\" kalau butuh."
    lines = [f"{i}. {_quote(r['text'])}, {_when(r, now)}" for i, r in enumerate(items, 1)]
    return "Pengingatmu sekarang:\n" + "\n".join(lines)


def _cancel_reply(match: re.Match) -> str:
    everything = bool(match.group(1) or match.group(2))
    hint = match.group(3).strip(" ,.!?").lower()
    items = list_reminders()
    if not items:
        return f"Nggak ada pengingat yang aktif kok, {who()}."
    if everything:
        n = clear_reminders()
        return f"Oke, {n} pengingat sudah aku hapus semua."
    if hint:
        hint = re.sub(r"^(?:yang|soal|tentang|buat|untuk)\s+", "", hint)
        picked = [r for r in items if hint and (hint in r["text"].lower() or r["text"].lower() in hint)]
        if not picked and hint.isdigit() and 1 <= int(hint) <= len(items):
            picked = [items[int(hint) - 1]]
    else:
        picked = items if len(items) == 1 else []
    if len(picked) == 1:
        delete_reminder(picked[0]["id"])
        return f"Oke, pengingat {_quote(picked[0]['text'])} sudah aku hapus."
    now = datetime.now().astimezone()
    return (
        f"Yang mana yang mau dihapus, {who()}? Sebut nomor atau isinya, mis. \"hapus pengingat 2\", "
        "atau \"hapus semua pengingat\".\n" + _list_reply(now).split("\n", 1)[1]
    )


def _confirm(req: ReminderRequest, item: dict, now: datetime) -> str:
    due = datetime.fromisoformat(item["due_at"])
    what = f"soal {_quote(req.text)}" if req.text else ""
    if req.repeat_minutes:
        return f"Siap, {who()}! Aku ingatkan {what} tiap {describe_interval(req.repeat_minutes)}, mulai {describe_time(due, now)}.".replace("  ", " ")
    mins = (due - now).total_seconds() / 60
    soon = f" ({round(mins)} menit lagi)" if 1 <= mins < 90 else ""
    return f"Siap, {who()}! Aku ingatkan {what} {describe_time(due, now)}{soon}.".replace("  ", " ")


def handle_reminder_command(message: str, now: datetime | None = None) -> str | None:
    """Balasan untuk perintah pengingat (buat / lihat / hapus), atau None kalau bukan."""
    now = now or datetime.now().astimezone()
    if _LIST.search(message):
        return _list_reply(now)
    if m := _CANCEL.match(message.strip()):
        return _cancel_reply(m)
    req = parse_reminder(message, now)
    if req is None:
        return None
    if req.problem:
        return req.problem
    if req.due_at is None:
        about = f" soal {_quote(req.text)}" if req.text else ""
        return (
            f"Kapan aku harus mengingatkan{about}, {who()}? Sebut waktunya ya, mis. "
            "\"ingatkan aku meeting jam 3\", \"10 menit lagi\", atau \"tiap 50 menit\"."
        )
    try:
        item = add_reminder(req.text, req.due_at, req.repeat_minutes)
    except ReminderError as e:
        return str(e)
    return _confirm(req, item, now)


__all__ = [
    "ReminderError", "add_reminder", "claim_due", "clear_reminders", "delete_reminder", "describe_time",
    "handle_reminder_command", "is_reminder_command", "list_reminders", "parse_reminder",
]
