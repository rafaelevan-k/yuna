"""
Briefing pagi: cuaca, jadwal hari ini, dan berita singkat, dirangkai jadi sapaan Yuna.

- Cuaca dari Open-Meteo (gratis, tanpa API key). Yang dikirim ke sana hanya nama kota dari
  Pengaturan (lalu koordinatnya); tanpa kota, cuaca dilewati.
- Jadwal = pengingat Yuna yang jatuh tempo hari ini.
- Berita dari DuckDuckGo News, topik bisa diatur ("" = berita umum Indonesia).
- Model AI merangkainya jadi sapaan yang enak didengar. Kalau model belum diatur atau gagal,
  pakai templat. Tiap bagian boleh gagal sendiri; briefing tetap jadi dengan sisanya.
"""
import logging
import re
from datetime import datetime, timedelta

import httpx

from app.services import profile
from app.services.llm import ProviderError, complete
from app.services.reminders import store as reminder_store
from app.services.reminders import describe_time
from app.services.settings_store import get_model_config

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 8
MAX_NEWS = 3

# Kode cuaca WMO (Open-Meteo) → kata-kata
WEATHER = {
    0: "cerah", 1: "cerah berawan", 2: "berawan", 3: "mendung",
    45: "berkabut", 48: "berkabut",
    51: "gerimis", 53: "gerimis", 55: "gerimis lebat", 56: "gerimis dingin", 57: "gerimis dingin",
    61: "hujan ringan", 63: "hujan", 65: "hujan lebat", 66: "hujan dingin", 67: "hujan dingin lebat",
    71: "salju ringan", 73: "salju", 75: "salju lebat", 77: "butiran salju",
    80: "hujan lokal", 81: "hujan lokal", 82: "hujan lokal lebat",
    85: "hujan salju", 86: "hujan salju lebat",
    95: "badai petir", 96: "badai petir disertai es", 99: "badai petir disertai es",
}

SYSTEM = (
    "Kamu Yuna, asisten pribadi yang ceria dan hangat. Kamu menyusun briefing pagi yang akan "
    "DIUCAPKAN dengan suara, jadi tulis kalimat lisan yang mengalir: tanpa daftar, tanpa markdown, "
    "tanpa emoji, tanpa link."
)
PROMPT = """Susun briefing pagi untuk {name} dari data berikut. Bahasa Indonesia santai, maksimal 90 kata.
Urutan: sapaan selamat pagi, cuaca (sebut kalau perlu payung), jadwal hari ini, email yang belum dibaca (siapa
pengirimnya dan soal apa, singkat), lalu 2-3 berita paling penting dalam satu kalimat pendek masing-masing. Lewati bagian yang datanya kosong tanpa menyebutnya. Tutup dengan
semangat singkat. Jangan mengarang apa pun di luar data.

Waktu sekarang: {now}
Cuaca: {weather}
Jadwal hari ini: {schedule}
Email belum dibaca: {inbox}
Berita: {news}"""

_geo_cache: dict[str, dict | None] = {}
# Judul yang sebenarnya halaman kumpulan berita, bukan satu berita
_INDEX_PAGE = re.compile(
    r"^(?:berita|kabar|info)\b.*\b(?:terkini|terbaru|hari ini)\b|^(?:berita|news)\s*[-|:]|^(?:indeks|kumpulan)\b", re.IGNORECASE
)
MIN_TITLE_WORDS = 4  # "INDEKS BERITA", "Teknologi" dan sejenisnya bukan berita


# ------------------------------------------------------------------ cuaca
def _geocode(city: str) -> dict | None:
    key = city.lower()
    if key not in _geo_cache:
        r = httpx.get(GEOCODE_URL, params={"name": city, "count": 1, "language": "id"}, timeout=TIMEOUT)
        r.raise_for_status()
        results = r.json().get("results") or []
        _geo_cache[key] = results[0] if results else None
    return _geo_cache[key]


def weather(city: str) -> dict | None:
    """{city, now, low, high, rain, sky} atau None (tanpa kota / kota tidak ketemu / offline)."""
    if not city:
        return None
    try:
        place = _geocode(city)
        if not place:
            return None
        r = httpx.get(
            FORECAST_URL,
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,weather_code",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                "timezone": "auto",
                "forecast_days": 1,
            },
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        daily, current = data["daily"], data["current"]
        rain = (daily.get("precipitation_probability_max") or [None])[0]
        return {
            "city": place.get("name") or city,
            "now": round(current["temperature_2m"]),
            "low": round(daily["temperature_2m_min"][0]),
            "high": round(daily["temperature_2m_max"][0]),
            "rain": rain if isinstance(rain, (int, float)) else None,
            "sky": WEATHER.get(daily["weather_code"][0], WEATHER.get(current["weather_code"], "")),
        }
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as e:
        logger.warning("Cuaca untuk briefing gagal: %s", e)
        return None


def describe_weather(w: dict | None) -> str:
    if not w:
        return ""
    text = f"Di {w['city']} sekarang {w['now']} derajat, hari ini {w['sky']}, {w['low']} sampai {w['high']} derajat"
    if w["rain"] is not None:
        text += f", peluang hujan {w['rain']}%"
    return text + "."


# ------------------------------------------------------------------ jadwal
def todays_reminders(now: datetime | None = None) -> list[dict]:
    """Pengingat yang jatuh tempo dari sekarang sampai akhir hari ini."""
    now = now or datetime.now().astimezone()
    end = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), now.tzinfo)
    items = []
    for r in reminder_store.list_reminders():
        due = datetime.fromisoformat(r["due_at"])
        if now <= due < end:
            items.append({"text": r["text"], "time": describe_time(due, now), "start": due.isoformat(timespec="minutes")})
    return items


def todays_schedule(now: datetime | None = None) -> list[dict]:
    """Acara Google Calendar (kalau tersambung) + pengingat Yuna hari ini, urut waktu."""
    from app.services.gcal.assistant import todays_events  # gcal → llm → prompts → system_actions

    items = todays_events(now) + todays_reminders(now)
    return [{"text": i["text"], "time": i["time"]} for i in sorted(items, key=lambda i: i["start"])]


def describe_schedule(items: list[dict]) -> str:
    return "; ".join(f"{i['text']} ({i['time']})" for i in items)


# ------------------------------------------------------------------ email
def inbox_summary() -> tuple[list[dict], int]:
    """(email penting/utama yang belum dibaca, jumlahnya). Kosong kalau Gmail belum diatur atau gagal."""
    from app.services.mail import inbox  # mail → llm → prompts → system_actions

    try:
        return inbox.briefing_items()
    except Exception as e:  # offline / App Password salah: briefing tetap jalan
        logger.warning("Kotak masuk untuk briefing gagal dibaca: %s", e)
        return [], 0


def describe_inbox(items: list[dict], total: int) -> str:
    if not total:
        return ""
    listed = "; ".join(f"{i['from']}: {i['subject']}" + (" (penting)" if i["important"] else "") for i in items)
    more = f"; dan {total - len(items)} lainnya" if total > len(items) else ""
    return f"{total} email: {listed}{more}"


# ------------------------------------------------------------------ berita
def news(topic: str = "") -> list[dict]:
    """[{title, source}] berita hari ini, atau [] kalau gagal."""
    query = f"berita {topic}" if topic else "berita terkini Indonesia"
    try:
        from ddgs import DDGS

        found = []
        with DDGS(timeout=10) as ddgs:
            # Topik yang sepi berita hari ini: pakai berita minggu ini
            for limit in ("d", "w"):
                try:
                    found = ddgs.news(query, region="id-id", timelimit=limit, max_results=MAX_NEWS + 3)
                except Exception as e:  # ddgs melempar error kalau hasilnya kosong
                    logger.info("Berita (%s) kosong: %s", limit, e)
                if found:
                    break
        items, seen = [], set()
        for r in found:
            title = re.sub(r"\s+", " ", r.get("title") or "").strip()
            if len(title.split()) < MIN_TITLE_WORDS or title.lower() in seen or _INDEX_PAGE.search(title):
                continue
            seen.add(title.lower())
            items.append({"title": title, "source": (r.get("source") or "").strip()})
            if len(items) == MAX_NEWS:
                break
        return items
    except Exception as e:
        logger.warning("Berita untuk briefing gagal: %s", e)
        return []


# ------------------------------------------------------------------ rangkai
def _greeting(now: datetime) -> str:
    if now.hour < 11:
        return "Selamat pagi"
    if now.hour < 15:
        return "Selamat siang"
    if now.hour < 18:
        return "Selamat sore"
    return "Selamat malam"


def template(name: str, now: datetime, w: dict | None, schedule: list[dict], headlines: list[dict],
             mail: tuple[list[dict], int] = ([], 0)) -> str:
    """Briefing tanpa model AI."""
    parts = [f"{_greeting(now)}, {name}!"]
    if w:
        parts.append(describe_weather(w) + (" Jangan lupa bawa payung ya." if (w["rain"] or 0) >= 60 else ""))
    if schedule:
        parts.append("Jadwalmu hari ini: " + describe_schedule(schedule) + ".")
    else:
        parts.append("Hari ini jadwalmu kosong.")
    items, total = mail
    if total:
        first = items[0]
        others = f" dan {total - 1} lainnya" if total > 1 else ""
        parts.append(f"Ada {total} email belum dibaca, salah satunya dari {first['from']} soal {first['subject']}{others}.")
    if headlines:
        parts.append("Berita hari ini: " + "; ".join(h["title"] for h in headlines) + ".")
    parts.append("Semangat ya hari ini!")
    return " ".join(parts)


def build(now: datetime | None = None) -> dict:
    """{text, weather, schedule, news}: briefing lengkap, siap diucapkan."""
    now = now or datetime.now().astimezone()
    data = profile.public_profile()
    name = data["name"] or profile.FALLBACK_NAME
    w = weather(data["city"])
    schedule = todays_schedule(now)
    headlines = news(data["news_topic"])
    mail = inbox_summary()
    text = ""
    cfg = get_model_config()
    try:
        text = complete(
            cfg["provider"], cfg["model"], SYSTEM,
            PROMPT.format(
                name=name,
                now=f"{now:%A %d %B %Y %H.%M}",
                weather=describe_weather(w) or "(tidak ada)",
                schedule=describe_schedule(schedule) or "(tidak ada)",
                inbox=describe_inbox(*mail) or "(tidak ada)",
                news="; ".join(h["title"] for h in headlines) or "(tidak ada)",
            ),
            max_tokens=500,
        ).strip()
    except ProviderError as e:
        logger.info("Briefing memakai templat: %s", e)
    except Exception:
        logger.exception("Model gagal menyusun briefing, memakai templat")
    return {
        "text": text or template(name, now, w, schedule, headlines, mail),
        "weather": w,
        "schedule": schedule,
        "inbox": {"items": mail[0], "total": mail[1]},
        "news": headlines,
    }


# ------------------------------------------------------------------ perintah chat
_COMMAND = re.compile(
    r"^\W*(?:(?:hai|halo|yuna|tolong|coba|minta|kasih|bacain|bacakan|dong|aku|mau)[\s,]+)*"
    r"(?:briefing(?:\s+pagi)?|ringkasan\s+pagi|rangkuman\s+(?:pagi|hari\s+ini)|info\s+pagi(?:\s+ini)?)"
    r"(?:\s+(?:dong|ya|yuna|hari\s+ini|sekarang))*\W*$",
    re.IGNORECASE,
)


def is_briefing_command(message: str) -> bool:
    return bool(_COMMAND.match(message or ""))


def handle_briefing_command(message: str) -> str | None:
    """"briefing pagi dong" → teks briefing; selain itu None."""
    return build()["text"] if is_briefing_command(message) else None
