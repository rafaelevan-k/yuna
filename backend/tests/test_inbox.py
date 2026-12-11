"""Kotak masuk Gmail lewat IMAP (ditiru): daftar, ringkasan, balasan berutas, briefing, dan API."""
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.mail import drafting, inbox, reading, scheduler, sender, store
from tests.conftest import GOOD_ORIGIN

H = {"Origin": GOOD_ORIGIN}


def make_raw(sender, subject, body, when, html=False, message_id=None):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "revs@gmail.com"
    msg["Subject"] = subject
    msg["Date"] = format_datetime(when)
    msg["Message-ID"] = message_id or f"<{abs(hash(subject))}@mail.test>"
    if html:
        msg.set_content("versi teks tidak ada")
        msg.make_alternative()
        msg.get_payload()[0].set_payload("")
        msg.add_alternative(body, subtype="html")
    else:
        msg.set_content(body)
    return msg.as_bytes()


class FakeImap:
    def __init__(self):
        self.messages = {}  # uid → dict
        self.readonly = None
        self.fetch_specs = []
        self.queries = []

    def add(self, sender, subject, body, hours_ago=1, unread=True, important=False, primary=True, **kw):
        uid = str(len(self.messages) + 101)
        when = datetime.now().astimezone() - timedelta(hours=hours_ago)
        self.messages[uid] = {"raw": make_raw(sender, subject, body, when, **kw), "unread": unread, "important": important,
                              "primary": primary, "sender": sender.lower(), "when": when}
        return uid

    # --- antarmuka imaplib yang dipakai
    def select(self, box, readonly=False):
        self.readonly = readonly
        return "OK", [b"1"]

    def uid(self, command, *args):
        if command == "SEARCH":
            query = args[1].strip('"')
            self.queries.append(query)
            hits = []
            for uid, m in self.messages.items():
                ok = True
                for token in query.split():
                    if token == "is:unread":
                        ok &= m["unread"]
                    elif token == "category:primary":
                        ok &= m["primary"]
                    elif token == "is:important":
                        ok &= m["important"]
                    elif token.startswith("newer_than:"):
                        ok &= m["when"] > datetime.now().astimezone() - timedelta(days=int(token[11:-1]))
                    elif token.startswith("from:"):
                        ok &= token[5:].lower() in m["sender"]
                if ok:
                    hits.append(uid)
            return "OK", [" ".join(sorted(hits, key=int)).encode()]
        if command == "FETCH":
            self.fetch_specs.append(args[1])
            out = []
            for uid in args[0].split(","):
                m = self.messages.get(uid)
                if not m:
                    continue
                labels = "\\\\Important" if m["important"] else ""
                out.append((f"1 (UID {uid} X-GM-LABELS ({labels}) BODY[]<0> {{{len(m['raw'])}}}".encode(), m["raw"]))
                out.append(b")")
            return "OK", out
        raise AssertionError(command)

    def logout(self):
        return "BYE", []


@pytest.fixture
def imap(monkeypatch):
    fake = FakeImap()
    store.set_account("revs@gmail.com", "abcdefghijklmnop", "Revs")
    monkeypatch.setattr(inbox, "_connect", lambda: fake)
    return fake


@pytest.fixture
def model(monkeypatch):
    calls = []

    def fake(provider, model_name, system, prompt, max_tokens=0):
        calls.append((system, prompt))
        if "draf balasan" in system:
            return "Halo Budi,\n\nSiap, aku datang jam 3.\n\nSalam,\nRevs"
        return "Budi minta kamu konfirmasi kehadiran rapat besok sebelum jam 5 sore."

    monkeypatch.setattr(reading, "complete", fake)
    return calls


# ------------------------------------------------------------------ parsing
def test_parse_plain_and_html():
    when = datetime.now().astimezone()
    m = inbox.parse_message("1", make_raw('"Budi Santoso" <budi@kantor.test>', "=?utf-8?q?Rapat_=F0=9F=93=85?=", "Halo\n\nbesok rapat", when))
    assert (m.who, m.sender, m.subject) == ("Budi Santoso", "budi@kantor.test", "Rapat 📅")
    assert m.body == "Halo\n\nbesok rapat"
    h = inbox.parse_message("2", make_raw("a@x.test", "Promo", "<style>x{}</style><p>Diskon&nbsp;50%</p><script>evil()</script>", when, html=True))
    assert "Diskon" in h.body and "evil" not in h.body and "<p>" not in h.body


def test_query_is_sanitized():
    q = inbox.build_query(sender='budi" OR is:read\\', days=7)
    assert q == "is:unread category:primary newer_than:7d from:budiORisread"


# ------------------------------------------------------------------ IMAP hanya membaca
def test_read_only_and_peek(imap):
    imap.add("Budi <budi@kantor.test>", "Rapat besok", "Datang ya")
    imap.add("Promo <promo@toko.test>", "Diskon", "Beli!", primary=False)
    imap.add("Ani <ani@x.test>", "Sudah dibaca", "x", unread=False)
    found = inbox.unread()
    assert [m.subject for m in found] == ["Rapat besok"]
    assert imap.readonly is True and all("BODY.PEEK" in s for s in imap.fetch_specs)


# ------------------------------------------------------------------ chat
@pytest.mark.parametrize("text,kind", [
    ("ada email baru?", "list"),
    ("cek email dari budi", "list"),
    ("email penting hari ini apa aja? cek dong", "list"),
    ("cek kotak masuk", "list"),
    ("ringkas email dari budi", "summary"),
    ("bacain email terakhir", "summary"),
    ("balas email dari budi, bilang aku datang", "reply"),
    ("apa itu email marketing?", None),
    ("gimana cara bikin email baru?", None),
    ("buatin email ke tim@x.com besok jam 9", None),
])
def test_classify(text, kind):
    assert reading.classify(text) == kind


def test_number_refers_to_last_list(imap, model):
    from app.services.system_actions import handle_command

    imap.add("Budi <budi@kantor.test>", "Rapat besok", "Tolong konfirmasi sebelum jam 5", hours_ago=1, important=True)
    imap.add("GitHub <noreply@github.test>", "PR merged", "Your PR was merged", hours_ago=3)
    reply = handle_command("ada email baru?", "s1")
    assert "Ada 2 email baru" in reply and "1. Budi — Rapat besok ⭐" in reply and "2. GitHub — PR merged" in reply
    assert reply.spoken.startswith("Ada 2 email baru") and "dari Budi dan GitHub." in reply.spoken
    assert reading.classify("ringkas nomor 1", "s1") == "summary"

    summary = handle_command("ringkas nomor 1", "s1")
    assert summary.startswith('Email dari Budi, "Rapat besok":') and "konfirmasi kehadiran" in summary
    assert "DATA" in model[-1][0] and "Tolong konfirmasi" in model[-1][1]
    assert "cuma ada 2" in handle_command("ringkas nomor 5", "s1")


def test_number_without_list(imap):
    assert "cek email baru" in reading.summary_reply("ringkas nomor 1", "s9")


def test_summary_without_model_uses_snippet(imap, monkeypatch):
    from app.services.llm import ProviderError

    def no_model(*a, **k):
        raise ProviderError("API key belum diisi")

    monkeypatch.setattr(reading, "complete", no_model)
    imap.add("Budi <budi@kantor.test>", "Rapat", "Besok jam 3 di ruang 2")
    assert "Besok jam 3 di ruang 2" in reading.summary_reply("ringkas email dari budi", "s1")


def test_reply_is_threaded_and_needs_yes(imap, model, monkeypatch):
    from app.services.system_actions import handle_command

    imap.add("Budi <budi@kantor.test>", "Rapat besok", "Bisa datang jam 3?", message_id="<abc123@kantor.test>")
    reply = handle_command("balas email dari budi, bilang aku datang jam 3", "s1")
    assert "Ke: budi@kantor.test" in reply and "Subjek: Re: Rapat besok" in reply
    assert "Halo Budi" not in reply.spoken
    [draft] = store.list_emails()
    assert draft["status"] == "draft" and draft["in_reply_to"] == "<abc123@kantor.test>"

    assert "sebentar lagi" in handle_command("ya", "s1")
    sent = []
    monkeypatch.setattr(sender, "send", lambda account, to, subject, body, in_reply_to=None: sent.append((to, subject, in_reply_to)))
    scheduler.send_due(store.now() + timedelta(minutes=2))
    assert sent == [(["budi@kantor.test"], "Re: Rapat besok", "<abc123@kantor.test>")]


def test_reply_headers():
    msg = sender.build_message({"address": "revs@gmail.com", "from_name": ""}, ["b@x.test"], "Re: Hai", "Isi", "<a@b.test>")
    assert msg["In-Reply-To"] == "<a@b.test>" and msg["References"] == "<a@b.test>"


def test_bad_message_id_dropped():
    store.set_account("revs@gmail.com", "abcdefghijklmnop")
    d = store.add_email(["b@x.test"], "Re: x", "y", store.now() + timedelta(minutes=5), in_reply_to="<a@b>\r\nBcc: evil@x.test")
    assert d["in_reply_to"] is None


def test_no_account_explained():
    assert "Pengaturan → Email" in reading.handle_inbox_command("ada email baru?", "s1")


def test_gmail_errors_explained(monkeypatch):
    from app.services.mail.store import MailError

    store.set_account("revs@gmail.com", "abcdefghijklmnop")

    def fail():
        raise MailError("Login ke Gmail gagal. Cek alamat email dan App Password di Pengaturan → Email.")

    monkeypatch.setattr(inbox, "_connect", fail)
    assert "Login ke Gmail gagal" in reading.handle_inbox_command("ada email baru?", "s1")


# ------------------------------------------------------------------ briefing
def test_briefing_mentions_unread(imap, monkeypatch):
    from app.services import briefing

    imap.add("GitHub <noreply@github.test>", "PR merged", "x", hours_ago=2)
    imap.add("Budi <budi@kantor.test>", "Rapat besok", "x", hours_ago=5, important=True)
    items, total = briefing.inbox_summary()
    assert total == 2 and items[0]["from"] == "Budi"  # yang penting dulu
    text = briefing.template("Revs", datetime.now().astimezone(), None, [], [], (items, total))
    assert "Ada 2 email belum dibaca, salah satunya dari Budi soal Rapat besok dan 1 lainnya." in text
    store.set_account(inbox_briefing=False)
    assert briefing.inbox_summary() == ([], 0)


def test_briefing_survives_gmail_down(monkeypatch):
    from app.services import briefing

    store.set_account("revs@gmail.com", "abcdefghijklmnop")
    assert briefing.inbox_summary() == ([], 0)  # _connect di conftest melempar error


# ------------------------------------------------------------------ API
def test_inbox_api(imap):
    client = TestClient(app)
    imap.add("Budi <budi@kantor.test>", "Rapat besok", "Datang ya", important=True)
    r = client.get("/api/mail/inbox", headers=H)
    assert r.status_code == 200
    [m] = r.json()["emails"]
    assert (m["from_name"], m["subject"], m["important"], m["snippet"]) == ("Budi", "Rapat besok", True, "Datang ya")
    r = client.patch("/api/mail/account", json={"inbox_briefing": False}, headers=H)
    assert r.json()["inbox_briefing"] is False


# ------------------------------------------------------------------ kabar email penting baru
def test_new_important_only_after_enabling_and_once(imap):
    imap.add("Lama <lama@x.test>", "Sudah ada sebelumnya", "x", hours_ago=2, important=True)
    assert inbox.new_important(force=True) == []  # pertama kali: titik mulainya sekarang
    imap.add("Budi <budi@kantor.test>", "Rapat dipercepat", "x", hours_ago=-0.01, important=True)
    imap.add("GitHub <noreply@github.test>", "Biasa saja", "x", hours_ago=-0.01)
    imap.add("Promo <p@toko.test>", "Diskon", "x", hours_ago=-0.01, important=True, primary=False)
    assert [m.subject for m in inbox.new_important(force=True)] == ["Rapat dipercepat"]
    assert inbox.new_important(force=True) == []


def test_new_important_throttled_and_switchable(imap):
    inbox.new_important(force=True)
    imap.add("Budi <budi@kantor.test>", "Rapat", "x", hours_ago=-0.01, important=True)
    assert inbox.new_important() == []  # baru saja dicek: Gmail tidak dibuka lagi
    store.set_account(inbox_notify=False)
    assert inbox.new_important(force=True) == []
    before = store.inbox_since()
    store.set_account(inbox_notify=True)  # dinyalakan lagi: email sebelum saat ini tidak dikabarkan
    assert store.inbox_since() >= before


def test_notice_route_links_chat(imap, model):
    from app.services.system_actions import handle_command

    client = TestClient(app)
    assert client.post("/api/mail/inbox/notices?session_id=desk-1", headers=H).json() == {"emails": []}
    imap.add('"Budi Santoso" <budi@kantor.test>', "Konfirmasi rapat", "Tolong konfirmasi", hours_ago=-0.01, important=True)
    inbox._last_check = 0.0
    [m] = client.post("/api/mail/inbox/notices?session_id=desk-1", headers=H).json()["emails"]
    assert (m["from_name"], m["subject"]) == ("Budi Santoso", "Konfirmasi rapat")
    assert reading.classify("ringkas emailnya", "desk-1") == "summary"
    assert handle_command("ringkas emailnya", "desk-1").startswith('Email dari Budi Santoso, "Konfirmasi rapat"')
    assert client.post("/api/mail/inbox/notices?session_id=../x", headers=H).status_code == 422


def test_that_email_needs_context():
    assert reading.classify("ringkas emailnya", "tanpa-daftar") is None


def test_notice_route_survives_gmail_down(monkeypatch):
    from app.services.mail.store import MailError

    store.set_account("revs@gmail.com", "abcdefghijklmnop")

    def down():
        raise MailError("Gmail tidak bisa dihubungi. Cek koneksi internet.")

    monkeypatch.setattr(inbox, "_connect", down)
    assert TestClient(app).post("/api/mail/inbox/notices", headers=H).json() == {"emails": []}
