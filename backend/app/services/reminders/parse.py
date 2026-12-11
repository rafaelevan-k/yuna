"""
Membaca perintah pengingat dari kalimat biasa (tanpa LLM, jadi cepat dan bisa dites).

    "ingetin aku 10 menit lagi minum obat"        → 10 menit dari sekarang
    "ingatkan aku meeting jam 3"                  → 15.00 (atau 03.00 kalau itu yang lebih dekat)
    "tolong ingatkan besok jam 9 pagi bayar listrik"
    "ingatkan aku tiap 50 menit buat istirahat"   → berulang tiap 50 menit
    "ingetin nanti sore angkat jemuran"           → 16.00

Hanya kalimat yang DIAWALI kata perintah ("ingatkan", "ingetin", "remind me", "buat pengingat")
yang dianggap perintah, supaya "aku sering lupa ingatkan dia" tidak ikut terpicu.
Waktu memakai jam lokal komputer.
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.services.profile import name_words, who

MIN_DELAY = timedelta(seconds=5)
MAX_DELAY = timedelta(days=366)
MIN_REPEAT_MIN = 1
MAX_REPEAT_MIN = 7 * 24 * 60

_COMMAND = re.compile(
    r"^\s*(?:(?:hai|hei|hey|halo|yuna|tolong|coba|bisa|bisakah|please|pls|plis|minta|mohon)[\s,]+)*"
    r"(?:ingatkan|ingetin|ingatin|ingetkan|ngingetin|remind(?:\s+me)?|"
    r"(?:bikin|buat|buatkan|bikinin|pasang|set|tambah|tambahkan)\s+(?:pengingat|reminder|alarm))\b(.*)$",
    re.IGNORECASE | re.DOTALL,
)
_WHO = re.compile(r"^(?:\s*(?:aku|saya|gue|gw|gua|ku|me|kami|kita|ya|dong|yuna|revs|,)\b[\s,]*)+", re.IGNORECASE)

_NUMBERS = {
    "se": 1, "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7,
    "delapan": 8, "sembilan": 9, "sepuluh": 10, "setengah": 0.5, "seperempat": 0.25, "an": 1,
}
_NUM = r"(\d+(?:[.,]\d+)?|se(?=\s*(?:jam|menit|detik|hari))|satu|dua|tiga|empat|lima|enam|tujuh|delapan|sembilan|sepuluh|setengah|seperempat|an)"
_UNIT = r"(detik|dtk|menit|mnt|min|minutes?|jam|hours?|hari|days?)"
_UNIT_MIN = {
    "detik": 1 / 60, "dtk": 1 / 60, "menit": 1, "mnt": 1, "min": 1, "minute": 1, "minutes": 1,
    "jam": 60, "hour": 60, "hours": 60, "hari": 1440, "day": 1440, "days": 1440,
}
_REPEAT = re.compile(rf"\b(?:tiap|setiap|every|per)\s+(?:{_NUM}\s*)?{_UNIT}\b", re.IGNORECASE)
_DURATION = re.compile(
    rf"\b(?:dalam\s+(?:waktu\s+)?|in\s+)?{_NUM}\s*{_UNIT}(?:\s+(?:dan\s+)?(\d+)\s*(menit|mnt|detik))?(?:\s+(?:lagi|dari sekarang|later))?\b",
    re.IGNORECASE,
)
_CLOCK = re.compile(
    r"\b(?:jam|pukul|pkl\.?|at)\s*(\d{1,2})(?:\s*[:.]\s*(\d{2}))?(?:\s*(pagi|siang|sore|malam|subuh|am|pm))?\b",
    re.IGNORECASE,
)
# "1 jam 30 menit": "jam 30" di sini bagian dari durasi, bukan jam dinding
_NUM_BEFORE = re.compile(rf"(?:^|\s){_NUM}\s*$", re.IGNORECASE)
_DAY = re.compile(r"\b(besok|lusa|hari ini|nanti|tomorrow|today)\b", re.IGNORECASE)
_PART = re.compile(r"\b(pagi|siang|sore|malam|subuh)\b", re.IGNORECASE)
_PART_DEFAULT = {"subuh": 5, "pagi": 8, "siang": 12, "sore": 16, "malam": 20}
_FILLER = (
    r"untuk|buat|utk|bahwa|soal|tentang|kalau|kalo|klo|supaya|agar|biar|ya|dong|yuna|revs|nanti|"
    r"lagi|pada|pas|saat|waktu|ketika|mulai|to|about|that|please|aku|saya|ku|deh|ok|oke"
)
_EDGE_FILLER = re.compile(rf"^(?:(?:{_FILLER})\b[\s,]*)+|(?:[\s,]+\b(?:{_FILLER}))+$", re.IGNORECASE)


@dataclass(frozen=True)
class ReminderRequest:
    text: str
    due_at: datetime | None          # None = waktunya tidak ditemukan (tanya balik)
    repeat_minutes: int | None = None
    problem: str | None = None       # mis. waktu sudah lewat / terlalu jauh


def _number(raw: str | None) -> float:
    if not raw:
        return 1
    raw = raw.lower()
    return _NUMBERS[raw] if raw in _NUMBERS else float(raw.replace(",", "."))


def _hour24(hour: int, part: str | None) -> int:
    part = (part or "").lower()
    if part in ("pagi", "subuh", "am"):
        return 0 if hour == 12 else hour
    if part == "siang":
        return hour + 12 if hour < 11 else hour  # siang 1 = 13.00, siang 11/12 tetap
    if part in ("sore", "pm"):
        return hour + 12 if hour < 12 else hour
    if part == "malam":
        if hour == 12:
            return 0
        return hour + 12 if 6 <= hour < 12 else hour  # jam 2 malam = 02.00
    return hour


def _clock_time(
    now: datetime, hour: int, minute: int, part: str | None, day: str | None, is_24h: bool = False
) -> datetime | None:
    if hour > 24 or minute > 59:
        return None
    hour %= 24
    offset = {"besok": 1, "tomorrow": 1, "lusa": 2}.get((day or "").lower(), 0)
    base = (now + timedelta(days=offset)).replace(second=0, microsecond=0)
    if part:
        hours = [_hour24(hour, part)]
    elif hour == 0 or hour >= 12 or is_24h:
        hours = [hour]
    elif offset:
        hours = [hour + 12 if hour <= 6 else hour]  # "besok jam 3" = 15.00
    else:
        hours = [hour, hour + 12]  # "jam 3": mana yang lebih dulu datang, 03.00 atau 15.00
    candidates = [base.replace(hour=h, minute=minute) for h in hours]
    if not offset:
        # jam yang sudah lewat hari ini → besok
        candidates = [c if c > now else c + timedelta(days=1) for c in candidates]
    return min(candidates)


def _message(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    text = re.sub(r"\s+", " ", text).strip(" ,.!?;:-")
    names = name_words()
    for _ in range(3):
        text = _EDGE_FILLER.sub("", text).strip(" ,.!?;:-")
        words = text.split()
        while words and words[0].lower().strip(",") in names:
            words.pop(0)
        while words and words[-1].lower().strip(",.!?") in names:
            words.pop()
        text = " ".join(words).strip(" ,.!?;:-")
    return text


def _blank(text: str, span: tuple[int, int]) -> str:
    """Hapus bagian yang sudah terbaca tanpa menggeser posisi bagian lain."""
    return text[: span[0]] + " " * (span[1] - span[0]) + text[span[1]:]


def _clock_match(text: str) -> re.Match | None:
    for m in _CLOCK.finditer(text):
        if not _NUM_BEFORE.search(text[: m.start()]):
            return m
    return None


def is_reminder_command(message: str) -> bool:
    return bool(_COMMAND.match(message.strip()))


def parse_reminder(message: str, now: datetime | None = None) -> ReminderRequest | None:
    """None = bukan perintah pengingat. Selain itu ReminderRequest (due_at None = waktu tidak jelas)."""
    match = _COMMAND.match(message.strip())
    if not match:
        return None
    now = now or datetime.now().astimezone()
    rest = _WHO.sub("", match.group(1).strip(), count=1)
    spans: list[tuple[int, int]] = []
    due = None
    repeat = None

    work = rest  # salinan yang bagian terbacanya dikosongkan
    if m := _REPEAT.search(rest):
        minutes = _number(m.group(1)) * _UNIT_MIN[m.group(2).lower()]
        repeat = round(minutes)
        spans.append(m.span())
        work = _blank(work, m.span())
        if not MIN_REPEAT_MIN <= repeat <= MAX_REPEAT_MIN:
            return ReminderRequest(_message(rest, spans), None, None, f"Pengingat berulang bisa tiap 1 menit sampai tiap 7 hari, {who()}.")

    clock = _clock_match(work)
    day = _DAY.search(work)
    duration = None if clock else _DURATION.search(work)

    if clock:
        part = clock.group(3) or (p.group(1) if (p := _PART.search(work)) else None)
        is_24h = len(clock.group(1)) == 2 and clock.group(1).startswith("0")  # "09.15"
        due = _clock_time(
            now, int(clock.group(1)), int(clock.group(2) or 0), part, day.group(1) if day else None, is_24h
        )
        spans.append(clock.span())
        if not clock.group(3) and (p := _PART.search(work)):
            spans.append(p.span())
    elif duration:
        minutes = _number(duration.group(1)) * _UNIT_MIN[duration.group(2).lower()]
        if duration.group(3):
            minutes += int(duration.group(3)) * _UNIT_MIN[duration.group(4).lower()]
        due = now + timedelta(minutes=minutes)
        spans.append(duration.span())
    elif part_match := _PART.search(work):
        part = part_match.group(1).lower()
        offset = {"besok": 1, "tomorrow": 1, "lusa": 2}.get(day.group(1).lower(), 0) if day else 0
        due = (now + timedelta(days=offset)).replace(hour=_PART_DEFAULT[part], minute=0, second=0, microsecond=0)
        if due <= now:
            due += timedelta(days=1)
        spans.append(part_match.span())
    elif day and day.group(1).lower() in ("besok", "lusa", "tomorrow"):
        offset = 2 if day.group(1).lower() == "lusa" else 1
        due = (now + timedelta(days=offset)).replace(hour=9, minute=0, second=0, microsecond=0)
    elif repeat:
        due = now + timedelta(minutes=repeat)
    if day:
        spans.append(day.span())

    text = _message(rest, spans)
    if due is None:
        return ReminderRequest(text, None, repeat)
    if due - now < MIN_DELAY:
        return ReminderRequest(text, None, repeat, f"Waktunya terlalu dekat, {who()}. Kasih jeda minimal beberapa detik ya.")
    if due - now > MAX_DELAY:
        return ReminderRequest(text, None, repeat, f"Waktunya terlalu jauh, {who()}. Pengingat paling lama setahun ke depan.")
    return ReminderRequest(text, due, repeat)
