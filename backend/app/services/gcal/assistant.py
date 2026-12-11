"""
Google Calendar lewat chat, pengingat sebelum acara, dan jadwal untuk briefing.

- "besok aku ada acara apa?", "jadwalku minggu ini", "cek kalender hari Jumat" → dibaca langsung (tanpa model)
- "tambahkan rapat tim Jumat jam 2 ke kalender" → model mengurai waktunya, acara dibuat;
  "batalin" sesudahnya menghapusnya lagi
"""
import json
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

from app.services import profile
from app.services.gcal import api, store
from app.services.gcal.store import CalendarError
from app.services.llm import ProviderError, complete
from app.services.reminders import describe_time
from app.services.settings_store import get_model_config

logger = logging.getLogger(__name__)

UNDO_S = 10 * 60
MAX_LISTED = 8
_DAYS = ["senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu"]
_DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

_CAL = re.compile(r"\b(?:kalender|kalendar|calendar|gcal|agenda)(?:ku|nya)?\b", re.IGNORECASE)
_EVENT = re.compile(r"\b(?:acara|jadwal|agenda|event|meeting|rapat|janji|kegiatan)(?:ku|nya)?\b", re.IGNORECASE)
_ADD = re.compile(
    r"\b(?:tambah|tambahin|tambahkan|masukin|masukkan|masukan|catat|catatkan|catetin|bikin|bikinin|bikinkan|"
    r"buat|buatin|buatkan|jadwalkan|jadwalin|taruh|simpan|pasang|add)\b",
    re.IGNORECASE,
)
_WHEN = re.compile(
    r"\b(?:hari\s+ini|besok|lusa|nanti|minggu\s+ini|minggu\s+depan|pekan\s+ini|pekan\s+depan|bulan\s+ini|"
    r"tanggal|tgl|jam|pukul|pagi|siang|sore|malam|senin|selasa|rabu|kamis|jumat|jum'at|sabtu|minggu)\b",
    re.IGNORECASE,
)
_ASK = re.compile(r"\?|\b(?:apa|apa\s*aja|apa\s*saja|ada|kapan|kosong|cek|lihat|liat|lihatin|kasih\s+tahu|kasih\s+tau|gimana)\b", re.IGNORECASE)
_HOW_TO = re.compile(r"\b(?:cara|caranya|tips|contoh|bagaimana\s+cara|gimana\s+cara|tutorial)\b", re.IGNORECASE)
_EMAIL = re.compile(r"\b(?:e-?mail|surel|imel)\b", re.IGNORECASE)
_UNDO = re.compile(
    r"^\W*(?:(?:eh|yuna|eh\s+yuna)[\s,]+)?(?:batal|batalin|batalkan|gak\s+jadi|ga\s+jadi|nggak\s+jadi|enggak\s+jadi|"
    r"tidak\s+jadi|hapus|hapusin|hapus\s+lagi|undo|cancel)(?:\s+(?:aja|saja|dong|deh|ya|acaranya|yang\s+tadi|tadi))*\W*$",
    re.IGNORECASE,
)

_undo: dict[str, tuple[str, str, float]] = {}  # sesi → (event id, judul, waktu)
_undo_lock = threading.Lock()


# ------------------------------------------------------------------ teks
def describe_event(event: api.Event, now: datetime) -> str:
    if event.all_day:
        days = (event.start.date() - now.date()).days
        when = "seharian" if days == 0 else ("besok seharian" if days == 1 else f"{_day_label(event.start.date(), now)} seharian")
    else:
        when = describe_time(event.start, now)
    where = f" di {event.location}" if event.location else ""
    return f"{event.title} ({when}{where})"


def _day_label(day: date, now: datetime) -> str:
    days = (day - now.date()).days
    if days == 0:
        return "hari ini"
    if days == 1:
        return "besok"
    if days == 2:
        return "lusa"
    year = f" {day.year}" if day.year != now.year else ""
    return f"{_DAY_NAMES[day.weekday()]} {day.day} {_MONTHS[day.month - 1]}{year}"


# ------------------------------------------------------------------ rentang tanggal dari kalimat
def day_range(text: str, now: datetime) -> tuple[datetime, datetime, str]:
    """(mulai, selesai, label) dari "besok", "minggu ini", "hari jumat", "tanggal 20"... Default: hari ini."""
    t = text.lower()
    today = now.date()

    def span(first: date, days: int, label: str):
        start = datetime.combine(first, datetime.min.time(), now.tzinfo)
        return start, start + timedelta(days=days), label

    if re.search(r"\blusa\b", t):
        return span(today + timedelta(days=2), 1, "lusa")
    if re.search(r"\bbesok\b", t):
        return span(today + timedelta(days=1), 1, "besok")
    if re.search(r"\b(?:minggu|pekan)\s+depan\b", t):
        monday = today + timedelta(days=7 - today.weekday())
        return span(monday, 7, "minggu depan")
    if re.search(r"\b(?:minggu|pekan)\s+ini\b", t):
        return span(today, 7 - today.weekday(), "minggu ini")
    if re.search(r"\bbulan\s+ini\b", t):
        first_next = (today.replace(day=28) + timedelta(days=4)).replace(day=1)
        return span(today, (first_next - today).days, "bulan ini")
    if m := re.search(r"\b(?:tanggal|tgl)\s*(\d{1,2})\b", t):
        day = int(m.group(1))
        for months_ahead in range(0, 3):
            year, month = today.year, today.month + months_ahead
            year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
            try:
                target = date(year, month, day)
            except ValueError:
                continue
            if target >= today:
                return span(target, 1, f"tanggal {day}")
    for i, name in enumerate(_DAYS):
        if re.search(rf"\b(?:hari\s+)?{name}\b", t) and not re.search(r"\bminggu\s+(?:ini|depan|lalu)\b", t):
            ahead = (i - today.weekday()) % 7
            target = today + timedelta(days=ahead)
            return span(target, 1, "hari ini" if ahead == 0 else f"hari {_DAY_NAMES[i]}")
    return span(today, 1, "hari ini")


# ------------------------------------------------------------------ deteksi
def is_list_request(message: str) -> bool:
    if _ADD.search(message) or _EMAIL.search(message) or _HOW_TO.search(message):
        return False
    return bool((_CAL.search(message) or _EVENT.search(message)) and _ASK.search(message)
                and (_WHEN.search(message) or _CAL.search(message)))


def is_add_request(message: str) -> bool:
    if _EMAIL.search(message) or _HOW_TO.search(message):
        return False
    return bool(_ADD.search(message) and (_CAL.search(message) or _EVENT.search(message)) and _WHEN.search(message))


# ------------------------------------------------------------------ baca
def list_reply(message: str, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    start, end, label = day_range(message, now)
    if label == "hari ini":
        start = max(start, now - timedelta(hours=1))  # yang sudah lama lewat tidak perlu disebut
    events = api.list_events(start, end)
    name = profile.who()
    if not events:
        return f"Kalendermu {label} kosong, {name}. Nggak ada acara."
    shown = [f"- {describe_event(e, now)}" for e in events[:MAX_LISTED]]
    more = f"\n…dan {len(events) - MAX_LISTED} acara lain." if len(events) > MAX_LISTED else ""
    return f"Acaramu {label}, {name}:\n" + "\n".join(shown) + more


# ------------------------------------------------------------------ tambah
SYSTEM = "Kamu mengubah permintaan pengguna menjadi data acara kalender. Jawab HANYA dengan satu objek JSON."
PROMPT = """Sekarang: {now} ({weekday}). Zona waktu lokal pengguna.

Permintaan:
\"\"\"{message}\"\"\"

Kembalikan JSON dengan kunci:
- "title": nama acara singkat dan jelas (mis. "Rapat tim"), tanpa kata waktu.
- "start": "YYYY-MM-DDTHH:MM", atau "YYYY-MM-DD" kalau acara seharian / tanpa jam.
  Hari tanpa tanggal = hari itu yang terdekat ke depan. "jam 2" tanpa keterangan = 14:00 kalau masuk akal untuk acara kerja.
- "end": "YYYY-MM-DDTHH:MM" kalau disebut durasi/jam selesai, selain itu null.
- "all_day": true kalau tidak ada jam.
- "location": tempat kalau disebut, selain itu "".
- "missing": apa yang kurang (mis. "tanggal acara"), atau null."""


def _parse_time(value) -> tuple[datetime | None, bool]:
    if not isinstance(value, str) or not value.strip():
        return None, False
    value = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.combine(date.fromisoformat(value), datetime.min.time()).astimezone(), True
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None, False
    return (parsed if parsed.tzinfo else parsed.astimezone()), False


def parse_plan(raw: str) -> dict | None:
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    start, date_only = _parse_time(data.get("start"))
    end, _ = _parse_time(data.get("end"))
    text = lambda key: data.get(key).strip() if isinstance(data.get(key), str) else ""  # noqa: E731
    return {
        "title": text("title"),
        "start": start,
        "end": end,
        "all_day": bool(data.get("all_day")) or date_only,
        "location": text("location"),
        "missing": text("missing"),
    }


def add_reply(message: str, session_id: str | None, now: datetime | None = None) -> str:
    now = now or datetime.now().astimezone()
    name = profile.who()
    cfg = get_model_config()
    try:
        raw = complete(
            cfg["provider"], cfg["model"], SYSTEM,
            PROMPT.format(now=now.strftime("%Y-%m-%dT%H:%M"), weekday=_DAY_NAMES[now.weekday()], message=message[:2000]),
            max_tokens=400,
        )
    except ProviderError as e:
        return f"Untuk menambah acara aku butuh model AI, tapi sekarang belum bisa dipakai ({e})."
    plan = parse_plan(raw)
    if not plan or not plan["title"]:
        return f"Maaf {name}, aku belum nangkep acaranya. Coba sebutkan nama acara dan waktunya ya."
    if not plan["start"]:
        return f"Acaranya kapan, {name}? Sebutkan hari atau tanggalnya ya."
    if plan["start"].date() < now.date() or (not plan["all_day"] and plan["start"] < now - timedelta(minutes=5)):
        return f"Waktunya sudah lewat, {name}. Sebutkan waktu yang akan datang ya."
    event = api.create_event(plan["title"], plan["start"], plan["end"], plan["all_day"], plan["location"])
    if session_id:
        with _undo_lock:
            _undo[session_id] = (event.id, event.title, time.monotonic())
    return f"Sudah aku tambahkan ke Google Calendar: {describe_event(event, now)}. Kalau salah, bilang \"batalin\" ya."


def answer_undo(session_id: str | None, message: str) -> str | None:
    """"batalin" sesudah menambah acara → acaranya dihapus lagi. Selain itu None (pertanyaannya dilupakan)."""
    if not session_id:
        return None
    with _undo_lock:
        pending = _undo.pop(session_id, None)
    if not pending or time.monotonic() - pending[2] > UNDO_S:
        return None
    if not _UNDO.match(message):
        return None
    try:
        api.delete_event(pending[0])
    except CalendarError as e:
        return f"Acaranya belum bisa aku hapus: {e}"
    return f"Oke, \"{pending[1]}\" sudah aku hapus dari kalender."


# ------------------------------------------------------------------ pintu masuk dari chat
def handle_calendar_command(message: str, session_id: str | None) -> str | None:
    if (reply := answer_undo(session_id, message)) is not None:
        return reply
    adding, listing = is_add_request(message), is_list_request(message)
    if not (adding or listing):
        return None
    if not store.connected():
        if _CAL.search(message):
            return "Google Calendar belum tersambung. Sambungkan dulu di Pengaturan → Kalender ya."
        return None  # "jadwalku besok apa?" tanpa kalender: biar model yang menjawab
    try:
        return add_reply(message, session_id) if adding else list_reply(message)
    except CalendarError as e:
        return f"Maaf {profile.who()}, {e}"


# ------------------------------------------------------------------ pengingat & briefing
def due_notices(now: datetime | None = None) -> list[dict]:
    """Acara yang mulai dalam `remind_minutes` menit dan belum diingatkan (masing-masing sekali)."""
    data = store.get()
    minutes = data["remind_minutes"]
    if not minutes or not store.connected():
        return []
    now = now or datetime.now().astimezone()
    # Rentang dibulatkan ke 5 menit supaya cache-nya terpakai di beberapa panggilan berturut-turut
    window_start = now.replace(second=0, microsecond=0) - timedelta(minutes=now.minute % 5)
    events = api.list_events(window_start, window_start + timedelta(minutes=minutes + 10), cached=True)
    out = []
    for e in events:
        if e.all_day or not (e.start - timedelta(minutes=minutes) <= now < e.start):
            continue
        if store.mark_notified(f"{e.id}@{e.start.isoformat(timespec='minutes')}", e.start):
            out.append({**e.public(), "minutes_left": max(1, round((e.start - now).total_seconds() / 60))})
    return out


def todays_events(now: datetime | None = None) -> list[dict]:
    """Acara hari ini (yang belum selesai) untuk briefing: [{text, time, start}]. Kosong kalau tidak tersambung/gagal."""
    if not store.connected():
        return []
    now = now or datetime.now().astimezone()
    start = datetime.combine(now.date(), datetime.min.time(), now.tzinfo)
    try:
        events = api.list_events(start, start + timedelta(days=1))
    except CalendarError as e:
        logger.warning("Kalender untuk briefing gagal dibaca: %s", e)
        return []
    items = []
    for e in events:
        if e.end <= now and not e.all_day:
            continue
        where = f" di {e.location}" if e.location else ""
        items.append({"text": e.title, "time": ("seharian" if e.all_day else describe_time(e.start, now)) + where,
                      "start": e.start.isoformat(timespec="minutes")})
    return items
