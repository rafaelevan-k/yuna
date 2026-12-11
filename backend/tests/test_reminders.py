from datetime import datetime, timedelta, timezone

import pytest

from app.services import reminders
from app.services.reminders import handle_reminder_command, parse_reminder
from app.services.reminders.store import claim_due, list_reminders

TZ = timezone(timedelta(hours=7))
NOW = datetime(2026, 12, 11, 10, 20, 0, tzinfo=TZ)  # Jumat, 10.20


def at(day_offset=0, hour=0, minute=0):
    return (NOW + timedelta(days=day_offset)).replace(hour=hour, minute=minute, second=0, microsecond=0)


@pytest.mark.parametrize(
    "message, due, text",
    [
        ("ingetin aku 10 menit lagi minum obat", NOW + timedelta(minutes=10), "minum obat"),
        ("Yuna, ingatkan aku dalam 1 jam 30 menit untuk angkat jemuran", NOW + timedelta(minutes=90), "angkat jemuran"),
        ("ingatkan aku setengah jam lagi buat telpon ibu", NOW + timedelta(minutes=30), "telpon ibu"),
        ("ingetin sejam lagi cek oven", NOW + timedelta(hours=1), "cek oven"),
        ("ingatkan aku meeting jam 3", at(0, 15), "meeting"),
        ("ingatkan aku meeting jam 3 pagi", at(1, 3), "meeting"),
        ("tolong ingatkan aku jam 15:30 kirim laporan", at(0, 15, 30), "kirim laporan"),
        ("ingatkan aku pukul 09.15 standup", at(1, 9, 15), "standup"),  # 09.15 sudah lewat → besok
        ("ingatkan aku jam 11", at(0, 11), ""),
        ("ingetin besok jam 9 pagi bayar listrik", at(1, 9), "bayar listrik"),
        ("ingetin besok jam 3 rapat", at(1, 15), "rapat"),
        ("ingetin aku jam 8 malam nonton", at(0, 20), "nonton"),
        ("ingatkan jam 2 malam", at(1, 2), ""),
        ("ingetin nanti sore angkat jemuran", at(0, 16), "angkat jemuran"),
        ("ingatkan aku besok pagi olahraga", at(1, 8), "olahraga"),
        ("ingatkan aku besok kumpulin tugas", at(1, 9), "kumpulin tugas"),
        ("remind me in 5 minutes to stretch", NOW + timedelta(minutes=5), "stretch"),
        ("buat pengingat lusa jam 10 servis motor", at(2, 10), "servis motor"),
    ],
)
def test_parse_times(message, due, text):
    req = parse_reminder(message, NOW)
    assert req is not None and req.problem is None
    assert req.due_at == due
    assert req.text == text
    assert req.repeat_minutes is None


def test_parse_repeat():
    req = parse_reminder("ingatkan aku tiap 50 menit buat istirahat", NOW)
    assert req.repeat_minutes == 50 and req.due_at == NOW + timedelta(minutes=50) and req.text == "istirahat"
    req = parse_reminder("ingetin setiap jam minum air", NOW)
    assert req.repeat_minutes == 60 and req.text == "minum air"
    req = parse_reminder("ingatkan aku tiap 2 jam mulai jam 13 peregangan", NOW)
    assert req.repeat_minutes == 120 and req.due_at == at(0, 13) and req.text == "peregangan"


@pytest.mark.parametrize(
    "message",
    ["aku sering lupa, ingatkan dia ya", "apa itu reminder?", "jam 3 nanti aku meeting", "buka notepad"],
)
def test_not_a_command(message):
    assert parse_reminder(message, NOW) is None
    assert handle_reminder_command(message, NOW) is None


def test_missing_time_asks_back():
    reply = handle_reminder_command("ingatkan aku bayar kos", NOW)
    assert "Kapan" in reply and "bayar kos" in reply
    assert list_reminders() == []


def test_too_far_or_too_close():
    assert "terlalu jauh" in handle_reminder_command("ingatkan aku 400 hari lagi", NOW)
    assert "terlalu dekat" in handle_reminder_command("ingatkan aku 1 detik lagi", NOW)
    assert list_reminders() == []


def test_create_list_cancel_flow():
    now = datetime.now().astimezone()
    reply = handle_reminder_command("ingetin aku 10 menit lagi minum obat", now)
    assert reply.startswith("Siap, Revs!") and "minum obat" in reply and "10 menit lagi" in reply
    handle_reminder_command("ingatkan aku tiap 50 menit istirahat", now)
    listed = handle_reminder_command("pengingat aku apa saja?", now)
    assert "minum obat" in listed and "tiap 50 menit" in listed

    assert "Yang mana" in handle_reminder_command("hapus pengingat", now)
    assert "istirahat" in handle_reminder_command("batalkan pengingat istirahat", now)
    assert [r["text"] for r in list_reminders()] == ["minum obat"]
    assert "minum obat" in handle_reminder_command("hapus pengingatnya", now)  # tinggal satu
    assert handle_reminder_command("hapus pengingat", now).startswith("Nggak ada")


def test_cancel_all_and_by_number():
    now = datetime.now().astimezone()
    for msg in ("ingatkan aku 5 menit lagi a", "ingatkan aku 10 menit lagi b", "ingatkan aku 15 menit lagi c"):
        handle_reminder_command(msg, now)
    assert "b" in handle_reminder_command("hapus pengingat 2", now)
    assert "2 pengingat" in handle_reminder_command("hapus semua pengingat", now)
    assert list_reminders() == []


def test_claim_once_and_repeat_skips_missed():
    now = datetime.now().astimezone()
    once = reminders.add_reminder("sekali", now + timedelta(minutes=1))
    rep = reminders.add_reminder("berulang", now + timedelta(minutes=1), repeat_minutes=10)
    assert claim_due(now) == []

    later = now + timedelta(minutes=35)  # PC sempat tidur: 4 jadwal terlewat
    fired = claim_due(later)
    assert [f["text"] for f in fired] == ["sekali", "berulang"]
    assert fired[0]["late_seconds"] == 34 * 60
    assert claim_due(later) == []  # tidak diulang
    left = list_reminders()
    assert [r["id"] for r in left] == [rep["id"]]
    assert datetime.fromisoformat(left[0]["due_at"]) == (now + timedelta(minutes=41)).replace(microsecond=0)
    assert once["id"] not in [r["id"] for r in left]


def test_chat_command_answered_without_model(client):
    r = client.post("/api/chat/stream", json={"message": "ingetin aku 10 menit lagi minum obat", "session_id": "r1"})
    assert r.status_code == 200 and "Siap, Revs!" in r.text
    assert [x["text"] for x in client.get("/api/reminders").json()["reminders"]] == ["minum obat"]


def test_api_create_claim_delete(client):
    due = (datetime.now().astimezone() + timedelta(seconds=30)).isoformat()
    created = client.post("/api/reminders", json={"text": "tes", "due_at": due}).json()
    assert client.post("/api/reminders/claim").json() == {"reminders": []}
    past = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat()
    assert client.post("/api/reminders", json={"text": "lewat", "due_at": past}).status_code == 400
    assert client.post("/api/reminders", json={"text": "", "due_at": due}).status_code == 422
    assert client.delete(f"/api/reminders/{created['id']}").status_code == 204
    assert client.delete(f"/api/reminders/{created['id']}").status_code == 404
    assert client.delete("/api/reminders/..%2Fsettings").status_code in (404, 422)
