"""Email terjadwal: akun, draf dari chat, persetujuan "ya", penjadwal, dan API."""
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.mail import drafting, scheduler, sender, store
from app.services.mail.store import MailError
from tests.conftest import GOOD_ORIGIN

H = {"Origin": GOOD_ORIGIN}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def account():
    store.set_account("revs@gmail.com", "abcd efgh ijkl mnop", "Revs")


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(sender, "send", lambda account, to, subject, body, in_reply_to=None: sent.append((account["address"], to, subject, body)))
    return sent


def later(**kw):
    return store.now() + timedelta(**kw)


# ------------------------------------------------------------------ akun & validasi
def test_account_hides_password_and_strips_spaces(account):
    assert store.public_account() == {"address": "revs@gmail.com", "from_name": "Revs", "password_set": True,
                                      "inbox_briefing": True, "inbox_notify": True}
    assert store.get_account()["app_password"] == "abcdefghijklmnop"


@pytest.mark.parametrize("bad", ["bukan-email", "a@b", "x@y.com\r\nBcc: evil@z.com", "<>@x.com"])
def test_bad_addresses_rejected(bad):
    with pytest.raises(MailError):
        store.clean_address(bad)


def test_recipients_split_and_deduped():
    assert store.clean_recipients("a@x.com, b@x.com; A@x.com") == ["a@x.com", "b@x.com"]


def test_subject_newlines_collapsed():
    assert store.clean_subject("Halo\r\nBcc: evil@x.com") == "Halo Bcc: evil@x.com"


def test_send_at_must_be_future():
    with pytest.raises(MailError):
        store.add_email(["a@x.com"], "S", "B", store.now() - timedelta(minutes=1))
    with pytest.raises(MailError):
        store.add_email(["a@x.com"], "S", "B", store.now() + timedelta(days=400))


def test_message_headers(account):
    msg = sender.build_message(store.get_account(), ["a@x.com", "b@x.com"], "Subjek", "Isi")
    assert msg["From"] == "Revs <revs@gmail.com>"
    assert msg["To"] == "a@x.com, b@x.com"
    assert msg.get_content().strip() == "Isi"


# ------------------------------------------------------------------ status & penjadwal
def test_draft_never_sent(account, outbox):
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5))
    assert email["status"] == "draft"
    assert scheduler.send_due(later(minutes=10)) == []
    assert outbox == []


def test_approve_needs_account():
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5))
    with pytest.raises(MailError, match="Pengaturan"):
        store.approve(email["id"])


def test_scheduled_email_sent_once(account, outbox):
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5), status="scheduled")
    assert scheduler.send_due(later(minutes=1)) == []
    scheduler.send_due(later(minutes=6))
    scheduler.send_due(later(minutes=7))
    assert outbox == [("revs@gmail.com", ["a@x.com"], "S", "B")]
    assert store.get_email(email["id"])["status"] == "sent"
    assert [n["id"] for n in store.claim_notices()] == [email["id"]]
    assert store.claim_notices() == []


def test_failure_recorded(account, monkeypatch):
    def boom(*a):
        raise MailError("Login ke Gmail gagal.")

    monkeypatch.setattr(sender, "send", boom)
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5), status="scheduled")
    scheduler.send_due(later(minutes=6))
    got = store.get_email(email["id"])
    assert got["status"] == "failed" and "Login" in got["error"]


def test_too_late_is_missed_not_sent(account, outbox):
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5), status="scheduled")
    scheduler.send_due(later(hours=13))
    assert outbox == []
    assert store.get_email(email["id"])["status"] == "missed"


def test_interrupted_send_not_resent(account, outbox):
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5), status="scheduled")
    store.take_due(later(minutes=6), scheduler.LATE_LIMIT)  # "sending", lalu backend mati
    store.recover_interrupted()
    scheduler.send_due(later(minutes=7))
    assert outbox == []
    assert store.get_email(email["id"])["status"] == "failed"


def test_edit_failed_becomes_draft_again(account):
    email = store.add_email(["a@x.com"], "S", "B", later(minutes=5), status="scheduled")
    store.finish(email["id"], "gagal")
    got = store.update_email(email["id"], send_at=later(hours=1))
    assert got["status"] == "draft" and got["error"] is None


# ------------------------------------------------------------------ dari chat
def plan(**over):
    send_at = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
    data = {
        "to": ["tim@kantor.com"],
        "event_title": "Gathering kantor",
        "event_start": (send_at + timedelta(days=1, hours=10)).strftime("%Y-%m-%dT%H:%M"),
        "send_at": send_at.strftime("%Y-%m-%dT%H:%M"),
        "subject": "Pengingat: Gathering kantor besok",
        "body": "Halo tim,\n\nBesok ada gathering kantor jam 7 malam.\n\nSalam,\nRevs",
        "missing": None,
    }
    data.update(over)
    return "Berikut datanya:\n" + json.dumps(data)


REQUEST = "Yuna, lusa ada gathering kantor jam 7 malam. Buatin email pengingat ke tim@kantor.com, kirim H-1 jam 9 pagi"


@pytest.fixture
def model(monkeypatch):
    replies = {"raw": plan()}
    monkeypatch.setattr(drafting, "complete", lambda *a, **kw: replies["raw"])
    return replies


@pytest.mark.parametrize("text", [
    REQUEST,
    "bikinin email ke budi@x.com buat ingetin rapat tanggal 20, kirim h-2",
    "tolong kirimkan email ke a@b.com besok jam 8 soal laporan",
])
def test_detects_email_requests(text):
    assert drafting.is_email_request(text)


@pytest.mark.parametrize("text", [
    "gimana cara bikin email di gmail besok?",
    "ingatkan aku meeting jam 3",
    "tolong buatin email lamaran kerja",          # tidak terjadwal: biar model yang menulis
    "email dari bos tadi bikin pusing",
])
def test_ignores_other_messages(text):
    assert not drafting.is_email_request(text)


def test_chat_drafts_then_yes_schedules(account, model):
    from app.services.reminders import list_reminders
    from app.services.system_actions import handle_command

    reply = handle_command(REQUEST, "s1")
    assert "Ke: tim@kantor.com" in reply and "Balas \"ya\"" in reply
    [email] = store.list_emails()
    assert email["status"] == "draft" and email["event"]["title"] == "Gathering kantor"
    assert [r["text"] for r in list_reminders()] == ["Gathering kantor"]

    assert "aku kirim" in handle_command("ya dong", "s1")
    assert store.list_emails()[0]["status"] == "scheduled"
    assert drafting.answer_pending("s1", "ya") is None  # sekali saja


def test_chat_cancel_keeps_draft(account, model):
    from app.services.system_actions import handle_command

    handle_command(REQUEST, "s1")
    assert "belum aku jadwalkan" in handle_command("gak jadi", "s1")
    assert store.list_emails()[0]["status"] == "draft"


def test_other_reply_drops_question(account, model):
    handle = drafting.handle_email_request
    handle(REQUEST, "s1")
    assert drafting.answer_pending("s1", "eh btw cuaca hari ini gimana?") is None
    assert drafting.answer_pending("s1", "ya") is None
    assert store.list_emails()[0]["status"] == "draft"


def test_without_account_saves_draft_only(model):
    reply = drafting.handle_email_request(REQUEST, "s1")
    assert "belum diatur" in reply
    assert drafting.answer_pending("s1", "ya") is None
    assert store.list_emails()[0]["status"] == "draft"


def test_missing_address_asks(account, model):
    model["raw"] = plan(to=[])
    assert "alamat mana" in drafting.handle_email_request(REQUEST, "s1")
    assert store.list_emails() == []


def test_garbage_from_model(account, model):
    model["raw"] = "maaf aku tidak tahu"
    assert "belum nangkep" in drafting.handle_email_request(REQUEST, "s1")


def test_model_error_explained(account, monkeypatch):
    from app.services.llm import ProviderError

    def fail(*a, **kw):
        raise ProviderError("API key belum diisi")

    monkeypatch.setattr(drafting, "complete", fail)
    assert "Pengaturan → Email" in drafting.handle_email_request(REQUEST, "s1")


# ------------------------------------------------------------------ API
def test_api_account_and_emails(client, outbox):
    r = client.patch("/api/mail/account", json={"address": "revs@gmail.com", "app_password": "abcdefghijklmnop"}, headers=H)
    assert r.status_code == 200 and r.json()["password_set"] and "app_password" not in r.json()
    assert client.get("/api/mail/account", headers=H).json()["address"] == "revs@gmail.com"

    send_at = (store.now() + timedelta(hours=2)).isoformat()
    r = client.post("/api/mail/emails", json={"to": ["a@x.com"], "subject": "S", "body": "B", "send_at": send_at}, headers=H)
    assert r.status_code == 201 and r.json()["status"] == "draft"
    email_id = r.json()["id"]
    assert client.post(f"/api/mail/emails/{email_id}/approve", headers=H).json()["status"] == "scheduled"
    assert client.post(f"/api/mail/emails/{email_id}/unapprove", headers=H).json()["status"] == "draft"
    assert client.patch(f"/api/mail/emails/{email_id}", json={"subject": "Baru"}, headers=H).json()["subject"] == "Baru"
    assert client.delete(f"/api/mail/emails/{email_id}", headers=H).status_code == 204
    assert client.get("/api/mail/emails", headers=H).json() == {"emails": [], "account_ready": True}

    assert client.post("/api/mail/account/test", headers=H).json() == {"sent_to": "revs@gmail.com"}
    assert outbox[0][1] == ["revs@gmail.com"]


def test_api_rejects_bad_input(client):
    send_at = (store.now() + timedelta(hours=2)).isoformat()
    r = client.post("/api/mail/emails", json={"to": ["x@y.com\nBcc: z@z.com"], "subject": "S", "body": "B", "send_at": send_at}, headers=H)
    assert r.status_code == 400
    assert client.post("/api/mail/emails/../approve", headers=H).status_code == 404
    assert client.post("/api/mail/account/test", headers=H).status_code == 400
    assert client.patch("/api/mail/account", json={"address": "bukan email"}, headers=H).status_code == 400


# ------------------------------------------------------------------ versi lisan
def test_draft_reply_has_short_spoken_summary(account, model):
    reply = drafting.handle_email_request(REQUEST, "s1")
    assert "Halo tim" in reply                       # teks lengkap: draf utuh
    assert "Halo tim" not in reply.spoken            # yang diucapkan: ringkasan saja
    assert "tim@kantor.com" in reply.spoken and "Pengingat Gathering kantor" in reply.spoken
    assert "ya atau batal" in reply.spoken


def test_spoken_summary_without_account(model):
    assert "belum diatur" in drafting.handle_email_request(REQUEST, "s1").spoken


def test_stream_sends_spoken_event_and_keeps_full_history(client, account, model):
    from app.services import memory

    res = client.post("/api/chat/stream", json={"message": REQUEST, "mode": "chat", "session_id": "mail1"}, headers=H)
    [event] = [b for b in res.text.split("\n\n") if b.startswith("event: spoken")]
    spoken = json.loads(event.split("data: ", 1)[1])
    assert spoken.startswith("Draf emailnya sudah siap") and "Halo tim" not in spoken
    assert "Halo tim" in memory.get_history("mail1")[-1]["content"]


def test_plain_direct_reply_has_no_spoken_event(client):
    res = client.post("/api/chat/stream", json={"message": "ingatkan aku minum obat 10 menit lagi", "mode": "chat", "session_id": "r1"}, headers=H)
    assert "event: spoken" not in res.text
