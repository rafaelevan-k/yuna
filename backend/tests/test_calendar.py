"""Google Calendar: OAuth (loopback + PKCE), API, chat, pengingat sebelum acara, dan briefing. Google ditiru."""
import json
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.gcal import api, assistant, oauth, store
from app.services.gcal.store import CalendarError
from tests.conftest import GOOD_ORIGIN

H = {"Origin": GOOD_ORIGIN}
CLIENT_ID = "1234-abc.apps.googleusercontent.com"
NOW = datetime(2026, 12, 14, 9, 0).astimezone()  # Senin


class FakeGoogle:
    """Kalender utama tiruan untuk api._send."""

    def __init__(self):
        self.events: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.unauthorized_once = False
        self.next_id = 1

    def add(self, title, start, end=None, all_day=False, location=""):
        eid = f"ev{self.next_id}"
        self.next_id += 1
        if all_day:
            item = {"start": {"date": start.date().isoformat()}, "end": {"date": (start.date() + timedelta(days=1)).isoformat()}}
        else:
            item = {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": (end or start + timedelta(hours=1)).isoformat()}}
        self.events[eid] = {"id": eid, "summary": title, "location": location, "status": "confirmed", **item}
        return eid

    def send(self, method, url, headers, **kw):
        self.calls.append((method, url))
        assert headers["Authorization"].startswith("Bearer ")
        if self.unauthorized_once:
            self.unauthorized_once = False
            return httpx.Response(401, json={})
        path = urlparse(url).path
        if method == "GET" and path.endswith("/calendars/primary"):
            return httpx.Response(200, json={"id": "revs@gmail.com"})
        if method == "GET" and path.endswith("/events"):
            lo = datetime.fromisoformat(kw["params"]["timeMin"])
            hi = datetime.fromisoformat(kw["params"]["timeMax"])
            items = [e for e in self.events.values() if self._overlaps(e, lo, hi)]
            items.sort(key=lambda e: api.parse_event(e).start)
            return httpx.Response(200, json={"items": items})
        if method == "POST" and path.endswith("/events"):
            eid = f"ev{self.next_id}"
            self.next_id += 1
            self.events[eid] = {"id": eid, "status": "confirmed", **kw["json"]}
            return httpx.Response(200, json=self.events[eid])
        if method == "DELETE":
            eid = path.rsplit("/", 1)[1]
            return httpx.Response(204 if self.events.pop(eid, None) else 404)
        return httpx.Response(404)

    @staticmethod
    def _overlaps(item, lo, hi):
        e = api.parse_event(item)
        return e.start < hi and e.end > lo


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(api, "_send", fake.send)
    monkeypatch.setattr(oauth, "_token_request", lambda data: {"access_token": "tok", "expires_in": 3600})
    return fake


@pytest.fixture
def connected(google):
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    store.update(refresh_token="refresh-1", account="revs@gmail.com")
    return google


@pytest.fixture
def client():
    return TestClient(app)


# ------------------------------------------------------------------ penyimpanan
def test_client_validation_and_public_view():
    with pytest.raises(CalendarError):
        store.set_client("bukan-client-id", "GOCSPX-secret_123")
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    assert store.public() == {"client_id": CLIENT_ID, "secret_set": True, "connected": False, "account": "",
                              "remind_minutes": 10}


def test_switching_client_drops_old_token():
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    store.update(refresh_token="r", account="a@x.com")
    store.set_client(CLIENT_ID, None)  # sama: token tetap
    assert store.connected()
    store.set_client("999-zzz.apps.googleusercontent.com", None)
    assert not store.connected() and store.get()["account"] == ""


def test_mark_notified_once():
    assert store.mark_notified("ev1@x", NOW)
    assert not store.mark_notified("ev1@x", NOW)


# ------------------------------------------------------------------ OAuth
def test_auth_url_uses_pkce_offline_and_narrow_scope():
    q = parse_qs(urlparse(oauth.auth_url(CLIENT_ID, "http://127.0.0.1:5555", "st", "ch")).query)
    assert q["code_challenge_method"] == ["S256"] and q["access_type"] == ["offline"]
    assert q["scope"] == ["https://www.googleapis.com/auth/calendar.events"]
    assert q["redirect_uri"] == ["http://127.0.0.1:5555"]


def test_start_needs_client():
    with pytest.raises(CalendarError):
        oauth.start(open_browser=False)


def _login(code_query: dict) -> httpx.Response:
    url = oauth.start(open_browser=False)
    q = parse_qs(urlparse(url).query)
    redirect = q["redirect_uri"][0]
    assert redirect.startswith("http://127.0.0.1:")
    params = {"state": q["state"][0], **code_query}
    return httpx.get(redirect, params=params, timeout=10)


def test_full_loopback_login(google, monkeypatch):
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    seen = {}

    def token(data):
        seen.update(data)
        return {"access_token": "tok", "refresh_token": "refresh-xyz", "expires_in": 3600}

    monkeypatch.setattr(oauth, "_token_request", token)
    res = _login({"code": "the-code"})
    assert res.status_code == 200 and "tersambung" in res.text
    assert seen["code"] == "the-code" and seen["grant_type"] == "authorization_code" and len(seen["code_verifier"]) >= 43
    assert oauth.status()["state"] == "connected"
    assert store.get()["refresh_token"] == "refresh-xyz"
    assert store.public()["account"] == "revs@gmail.com"


def test_login_rejects_wrong_state(google):
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    url = oauth.start(open_browser=False)
    redirect = parse_qs(urlparse(url).query)["redirect_uri"][0]
    res = httpx.get(redirect, params={"state": "palsu", "code": "x"}, timeout=10)
    assert res.status_code == 400
    assert not store.connected()
    oauth.stop()


def test_login_denied(google):
    store.set_client(CLIENT_ID, "GOCSPX-secret_123")
    _login({"error": "access_denied"})
    assert oauth.status() == {"state": "error", "error": "Login Google dibatalkan."}
    assert not store.connected()


def test_expired_refresh_token_needs_reconnect(connected, monkeypatch):
    def invalid(data):
        raise CalendarError("Izin Google Calendar sudah tidak berlaku. Sambungkan lagi di Pengaturan → Kalender.")

    monkeypatch.setattr(oauth, "_token_request", invalid)
    with pytest.raises(CalendarError, match="tidak berlaku"):
        oauth.access_token()
    assert not store.connected()


def test_disconnect_revokes_and_forgets(connected, monkeypatch):
    revoked = []
    monkeypatch.setattr(oauth, "_revoke", revoked.append)
    oauth.disconnect()
    assert revoked == ["refresh-1"] and not store.connected()


# ------------------------------------------------------------------ API
def test_parse_event_kinds():
    timed = api.parse_event({"id": "a", "summary": "Rapat", "start": {"dateTime": "2026-12-14T10:00:00Z"},
                             "end": {"dateTime": "2026-12-14T11:00:00Z"}})
    assert not timed.all_day and timed.start.utcoffset() is not None
    day = api.parse_event({"id": "b", "start": {"date": "2026-12-15"}, "end": {"date": "2026-12-16"}})
    assert day.all_day and day.title == "(tanpa judul)"
    assert api.parse_event({"id": "c", "status": "cancelled", "start": {"date": "2026-12-15"}}) is None


def test_retries_once_with_fresh_token(connected):
    connected.unauthorized_once = True
    assert api.account_email() == "revs@gmail.com"


def test_create_timed_and_all_day(connected):
    timed = api.create_event("Rapat tim", NOW + timedelta(days=4, hours=5))
    assert timed.end - timed.start == timedelta(hours=1)
    day = api.create_event("Libur", NOW + timedelta(days=10), all_day=True)
    body = connected.events[day.id]
    assert body["end"]["date"] > body["start"]["date"]
    api.delete_event(day.id)
    assert day.id not in connected.events
    with pytest.raises(CalendarError):
        api.delete_event("../x")


# ------------------------------------------------------------------ rentang tanggal
@pytest.mark.parametrize("text,first,days,label", [
    ("aku ada acara apa hari ini?", "2026-12-14", 1, "hari ini"),
    ("besok ada rapat?", "2026-12-15", 1, "besok"),
    ("lusa jadwalku apa", "2026-12-16", 1, "lusa"),
    ("jadwal minggu ini apa aja", "2026-12-14", 7, "minggu ini"),
    ("minggu depan ada apa", "2026-12-21", 7, "minggu depan"),
    ("hari jumat ada acara?", "2026-12-18", 1, "hari Jumat"),
    ("tanggal 20 ada apa", "2026-12-20", 1, "tanggal 20"),
    ("tanggal 3 ada apa", "2027-01-03", 1, "tanggal 3"),
])
def test_day_range(text, first, days, label):
    start, end, got = assistant.day_range(text, NOW)
    assert (start.date().isoformat(), (end - start).days, got) == (first, days, label)


@pytest.mark.parametrize("text", [
    "besok aku ada acara apa?", "jadwalku minggu ini apa aja", "cek kalender hari jumat", "ada rapat nggak hari ini?",
    "kalenderku kosong kapan?",
])
def test_list_requests(text):
    assert assistant.is_list_request(text) and not assistant.is_add_request(text)


@pytest.mark.parametrize("text", [
    "tambahkan rapat tim Jumat jam 2 ke kalender", "masukin ke kalender: dentist besok jam 10",
    "jadwalkan meeting sama klien tanggal 20 jam 3 sore",
])
def test_add_requests(text):
    assert assistant.is_add_request(text)


@pytest.mark.parametrize("text", [
    "gimana cara bikin jadwal belajar yang efektif?", "ingatkan aku minum obat jam 3",
    "buatin email ke tim@x.com soal rapat besok", "apa itu kalender gregorian",
])
def test_not_calendar(text):
    assert not assistant.is_add_request(text)
    assert not assistant.is_list_request(text) or "kalender" in text


# ------------------------------------------------------------------ chat
def test_list_reply(connected):
    connected.add("Rapat tim", NOW + timedelta(days=1, hours=1), location="Ruang 2")
    connected.add("Ulang tahun Ibu", NOW + timedelta(days=1), all_day=True)
    connected.add("Hari ini", NOW + timedelta(hours=2))
    reply = assistant.list_reply("besok ada acara apa?", NOW)
    assert reply.startswith("Acaramu besok, Revs:")
    assert "Ulang tahun Ibu (besok seharian)" in reply and "Rapat tim (besok jam 10.00 di Ruang 2)" in reply
    assert "Hari ini" not in reply
    assert "kosong" in assistant.list_reply("lusa ada apa?", NOW)


def test_chat_add_then_undo(connected, monkeypatch):
    from app.services.system_actions import handle_command

    start = (datetime.now() + timedelta(days=3)).replace(hour=14, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(assistant, "complete", lambda *a, **k: json.dumps(
        {"title": "Rapat tim", "start": start.strftime("%Y-%m-%dT%H:%M"), "end": None, "all_day": False, "location": ""}))
    reply = handle_command("tambahkan rapat tim hari kamis jam 2 ke kalender", "s1")
    assert "Sudah aku tambahkan ke Google Calendar: Rapat tim" in reply
    [event] = connected.events.values()
    assert event["summary"] == "Rapat tim"
    assert "sudah aku hapus" in handle_command("batalin", "s1")
    assert connected.events == {}


def test_undo_only_right_after(connected, monkeypatch):
    start = (datetime.now() + timedelta(days=3)).replace(hour=14, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(assistant, "complete", lambda *a, **k: json.dumps({"title": "Rapat", "start": start.strftime("%Y-%m-%dT%H:%M")}))
    assistant.handle_calendar_command("tambahkan rapat kamis jam 2 ke kalender", "s1")
    assert assistant.answer_undo("s1", "makasih ya") is None
    assert assistant.answer_undo("s1", "batalin") is None  # pertanyaannya sudah lewat
    assert len(connected.events) == 1


def test_add_rejects_past_and_missing(connected, monkeypatch):
    past = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    monkeypatch.setattr(assistant, "complete", lambda *a, **k: json.dumps({"title": "Rapat", "start": past}))
    assert "sudah lewat" in assistant.add_reply("tambahkan rapat kemarin ke kalender", "s1")
    monkeypatch.setattr(assistant, "complete", lambda *a, **k: json.dumps({"title": "Rapat", "start": None}))
    assert "kapan" in assistant.add_reply("tambahkan rapat ke kalender", "s1")
    assert connected.events == {}


def test_not_connected(google):
    assert "belum tersambung" in assistant.handle_calendar_command("cek kalender besok", "s1")
    assert assistant.handle_calendar_command("besok aku ada acara apa?", "s1") is None  # biar model menjawab


def test_calendar_errors_are_explained(connected, monkeypatch):
    def offline(*a, **k):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(api, "_send", offline)
    assert "koneksi internet" in assistant.handle_calendar_command("besok ada acara apa?", "s1")


# ------------------------------------------------------------------ pengingat sebelum acara
def test_due_notices_once(connected):
    now = datetime.now().astimezone()
    connected.add("Rapat tim", now + timedelta(minutes=8), location="Zoom")
    connected.add("Nanti sore", now + timedelta(hours=3))
    connected.add("Seharian", now, all_day=True)
    [notice] = assistant.due_notices(now)
    assert notice["title"] == "Rapat tim" and notice["minutes_left"] == 8 and notice["location"] == "Zoom"
    assert assistant.due_notices(now + timedelta(minutes=1)) == []


def test_due_notices_off(connected):
    store.set_remind_minutes(0)
    connected.add("Rapat", datetime.now().astimezone() + timedelta(minutes=3))
    assert assistant.due_notices() == []


# ------------------------------------------------------------------ briefing
def test_briefing_includes_calendar(connected, monkeypatch):
    from app.services import briefing

    now = datetime.now().astimezone().replace(hour=7, minute=0, second=0, microsecond=0)
    connected.add("Rapat tim", now + timedelta(hours=3))
    connected.add("Selesai tadi", now - timedelta(hours=3))
    schedule = briefing.todays_schedule(now)
    assert [s["text"] for s in schedule] == ["Rapat tim"]
    assert schedule[0]["time"] == "jam 10.00"


# ------------------------------------------------------------------ API route
def test_routes(client, google, monkeypatch):
    assert client.get("/api/calendar", headers=H).json()["connected"] is False
    assert client.put("/api/calendar/client", json={"client_id": "x"}, headers=H).status_code == 400
    r = client.put("/api/calendar/client", json={"client_id": CLIENT_ID, "client_secret": "GOCSPX-secret_123"}, headers=H)
    assert r.json()["secret_set"] and "client_secret" not in r.json()
    r = client.post("/api/calendar/connect", headers=H)
    assert r.json()["auth_url"].startswith("https://accounts.google.com/")
    assert client.get("/api/calendar", headers=H).json()["login"]["state"] == "waiting"
    oauth.stop()
    store.update(refresh_token="r1")
    assert client.patch("/api/calendar/settings", json={"remind_minutes": 7}, headers=H).status_code == 400
    assert client.patch("/api/calendar/settings", json={"remind_minutes": 15}, headers=H).json()["remind_minutes"] == 15
    start = (datetime.now().astimezone() + timedelta(days=1)).isoformat()
    r = client.post("/api/calendar/events", json={"title": "Rapat", "start": start}, headers=H)
    assert r.status_code == 201
    assert [e["title"] for e in client.get("/api/calendar/events", headers=H).json()["events"]] == ["Rapat"]
    assert client.delete(f"/api/calendar/events/{r.json()['id']}", headers=H).status_code == 204
    assert client.delete("/api/calendar/events/a-b", headers=H).status_code == 422
    assert client.post("/api/calendar/notices", headers=H).json() == {"events": []}
    monkeypatch.setattr(oauth, "_revoke", lambda token: None)
    assert client.post("/api/calendar/disconnect", headers=H).json()["connected"] is False
