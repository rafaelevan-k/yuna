"""Google Calendar API v3, kalender utama: baca, tambah, dan hapus acara."""
import logging
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import httpx

from app.services.gcal import oauth
from app.services.gcal.store import CalendarError

logger = logging.getLogger(__name__)

BASE = "https://www.googleapis.com/calendar/v3/calendars/primary"
TIMEOUT = 15
MAX_EVENTS = 50
TITLE_MAX = 200


@dataclass(frozen=True)
class Event:
    id: str
    title: str
    start: datetime
    end: datetime
    all_day: bool
    location: str = ""
    link: str = ""

    def public(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "start": self.start.isoformat(timespec="minutes"),
            "end": self.end.isoformat(timespec="minutes"),
            "all_day": self.all_day,
            "location": self.location,
            "link": self.link,
        }


def _send(method: str, url: str, headers: dict, **kwargs) -> httpx.Response:
    """Satu permintaan HTTP ke Google (diganti di test)."""
    return httpx.request(method, url, headers=headers, timeout=TIMEOUT, **kwargs)


def _request(method: str, url: str, **kwargs) -> httpx.Response:
    """Permintaan ber-token; diulang sekali dengan token baru kalau ditolak (401)."""
    for attempt in (0, 1):
        headers = {"Authorization": f"Bearer {oauth.access_token(force_refresh=attempt == 1)}"}
        try:
            res = _send(method, url, headers, **kwargs)
        except httpx.HTTPError:
            raise CalendarError("Google Calendar tidak bisa dihubungi. Cek koneksi internet.")
        if res.status_code != 401:
            return res
    raise CalendarError("Google menolak akses kalender. Sambungkan lagi di Pengaturan → Kalender.")


def _check(res: httpx.Response, what: str) -> dict:
    if res.status_code == 403:
        raise CalendarError(f"Google menolak {what}. Pastikan Google Calendar API sudah diaktifkan di project-mu.")
    if res.status_code == 404:
        raise CalendarError("Acaranya tidak ditemukan di kalender.")
    if res.status_code >= 400:
        raise CalendarError(f"Google Calendar error saat {what} ({res.status_code}).")
    return res.json() if res.content else {}


def _local_tz():
    return datetime.now().astimezone().tzinfo


def _parse_time(value: dict) -> tuple[datetime, bool]:
    if "dateTime" in value:
        return datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00")).astimezone(), False
    day = date.fromisoformat(value["date"])
    return datetime.combine(day, datetime.min.time(), _local_tz()), True


def parse_event(item: dict) -> Event | None:
    if item.get("status") == "cancelled" or "start" not in item:
        return None
    try:
        start, all_day = _parse_time(item["start"])
        end, _ = _parse_time(item.get("end") or item["start"])
    except (KeyError, ValueError):
        return None
    return Event(
        id=str(item.get("id", "")),
        title=(item.get("summary") or "(tanpa judul)").strip(),
        start=start,
        end=end,
        all_day=all_day,
        location=(item.get("location") or "").strip(),
        link=item.get("htmlLink") or "",
    )


def account_email() -> str:
    """Id kalender utama = alamat email akun Google-nya."""
    data = _check(_request("GET", BASE), "membaca kalender")
    return str(data.get("id") or "")


# Pengingat sebelum acara dicek tiap menit: simpan sebentar supaya tidak memanggil Google tiap menit
_cache: dict[tuple[str, str], tuple[float, list[Event]]] = {}
_cache_lock = threading.Lock()
CACHE_S = 4 * 60


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def list_events(start: datetime, end: datetime, cached: bool = False) -> list[Event]:
    """Acara yang beririsan dengan [start, end), urut waktu mulai."""
    key = (start.isoformat(timespec="minutes"), end.isoformat(timespec="minutes"))
    if cached:
        with _cache_lock:
            hit = _cache.get(key)
            if hit and time.monotonic() - hit[0] < CACHE_S:
                return hit[1]
    params = {
        "timeMin": start.isoformat(timespec="seconds"),
        "timeMax": end.isoformat(timespec="seconds"),
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": MAX_EVENTS,
    }
    data = _check(_request("GET", f"{BASE}/events", params=params), "membaca acara")
    events = [e for e in (parse_event(i) for i in data.get("items") or []) if e]
    if cached:
        with _cache_lock:
            _cache[key] = (time.monotonic(), events)
    return events


def create_event(title: str, start: datetime, end: datetime | None = None, all_day: bool = False,
                 location: str = "", description: str = "") -> Event:
    title = " ".join((title or "").split())
    if not title:
        raise CalendarError("Nama acaranya kosong.")
    if len(title) > TITLE_MAX:
        raise CalendarError(f"Nama acara maksimal {TITLE_MAX} karakter.")
    if all_day:
        first = start.date()
        last = end.date() if end and end.date() > first else first + timedelta(days=1)
        body = {"start": {"date": first.isoformat()}, "end": {"date": last.isoformat()}}
    else:
        start = start if start.tzinfo else start.astimezone()
        end = end if end and end > start else start + timedelta(hours=1)
        end = end if end.tzinfo else end.astimezone()
        body = {
            "start": {"dateTime": start.isoformat(timespec="seconds")},
            "end": {"dateTime": end.isoformat(timespec="seconds")},
        }
    body["summary"] = title
    if location.strip():
        body["location"] = location.strip()[:300]
    if description.strip():
        body["description"] = description.strip()[:2000]
    event = parse_event(_check(_request("POST", f"{BASE}/events", json=body), "menambah acara"))
    if not event:
        raise CalendarError("Google tidak mengembalikan acara yang dibuat.")
    clear_cache()
    return event


def delete_event(event_id: str) -> None:
    if not event_id or not event_id.replace("_", "").isalnum():
        raise CalendarError("Id acara tidak valid.")
    res = _request("DELETE", f"{BASE}/events/{event_id}")
    if res.status_code not in (204, 410):  # 410: sudah terhapus
        _check(res, "menghapus acara")
    clear_cache()
