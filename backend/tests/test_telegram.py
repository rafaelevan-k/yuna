"""Bot Telegram: pemasangan HP, keamanan chat lain, chat dari HP, dan kapan notifikasi dikirim ke HP."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.reminders import add_reminder
from app.services.telegram import bot, notify, store

TOKEN = "123456789:AAH" + "x" * 32
H = {"Origin": "http://localhost:5173"}


class FakeTelegram:
    def __init__(self):
        self.sent: list[dict] = []
        self.updates: list[dict] = []

    def __call__(self, token, method, params=None, timeout=15):
        assert token == TOKEN
        if method == "getMe":
            return {"username": "YunaRevsBot"}
        if method == "sendMessage":
            self.sent.append(params)
            return {"message_id": len(self.sent)}
        if method == "sendChatAction":
            return True
        if method == "getUpdates":
            out = [u for u in self.updates if u["update_id"] >= params["offset"]]
            return out
        raise AssertionError(method)

    def text(self, chat_id, text, update_id=None, name="Revs", chat_type="private"):
        self.updates.append({"update_id": update_id or 1000 + len(self.updates),
                             "message": {"chat": {"id": chat_id, "type": chat_type, "first_name": name},
                                         "from": {"first_name": name}, "text": text}})


@pytest.fixture
def tg(monkeypatch):
    fake = FakeTelegram()
    monkeypatch.setattr(bot, "_call", fake)
    return fake


@pytest.fixture
def client():
    return TestClient(app)


def pair(client, tg, chat_id=42):
    client.put("/api/telegram/token", json={"token": TOKEN}, headers=H)
    code = client.post("/api/telegram/pair", headers=H).json()["link"].split("start=")[1]
    tg.text(chat_id, f"/start {code}")
    bot.poll_once()
    return code


def test_token_checked_and_saved(client, tg):
    assert client.put("/api/telegram/token", json={"token": "bukan token"}, headers=H).status_code == 400
    r = client.put("/api/telegram/token", json={"token": f"  {TOKEN} "}, headers=H).json()
    assert r == {"token_set": True, "bot_username": "YunaRevsBot", "paired": False, "chat_name": "",
                 "mode": "away", "pairing": False}
    assert TOKEN not in str(client.get("/api/telegram", headers=H).json())  # token tidak dikirim balik


def test_pairing_with_one_time_code(client, tg):
    link = client.post("/api/telegram/pair", headers=H)
    assert link.status_code == 400  # belum ada token
    code = pair(client, tg)
    status = client.get("/api/telegram", headers=H).json()
    assert status["paired"] and status["chat_name"] == "Revs"
    assert "sudah tersambung" in tg.sent[-1]["text"]
    # kode tidak bisa dipakai lagi oleh orang lain
    tg.text(666, f"/start {code}", name="Orang")
    bot.poll_once()
    assert store.get()["chat_id"] == 42


def test_wrong_or_expired_code_and_strangers_ignored(client, tg, monkeypatch):
    client.put("/api/telegram/token", json={"token": TOKEN}, headers=H)
    client.post("/api/telegram/pair", headers=H)
    tg.text(7, "/start salah")
    tg.text(7, "ada email baru?")
    bot.poll_once()
    assert store.get()["chat_id"] is None and tg.sent == []
    code = store.new_pairing_code()
    monkeypatch.setattr(store.time, "monotonic", lambda: 10**9)  # kedaluwarsa
    assert not store.take_pairing_code(code)


def test_group_chats_ignored(client, tg):
    client.put("/api/telegram/token", json={"token": TOKEN}, headers=H)
    code = store.new_pairing_code()
    tg.text(-100, f"/start {code}", chat_type="group")
    bot.poll_once()
    assert store.get()["chat_id"] is None


def test_offset_advances(client, tg):
    pair(client, tg)
    assert store.get()["offset"] == 1001
    bot.poll_once()  # update lama tidak diproses ulang
    assert len(tg.sent) == 1


def test_chat_from_phone(client, tg, monkeypatch):
    pair(client, tg)
    tg.text(42, "ingatkan aku beli susu 10 menit lagi")
    bot.poll_once()
    assert "beli susu" in tg.sent[-1]["text"]
    tg.text(42, "buka notepad")
    bot.poll_once()
    assert "hanya bisa dari PC" in tg.sent[-1]["text"]
    tg.text(42, "/help")
    bot.poll_once()
    assert "chat denganku" in tg.sent[-1]["text"]


def test_long_reply_split(client, tg, monkeypatch):
    pair(client, tg)
    assert bot.send("a" * 9000)
    assert [len(m["text"]) for m in tg.sent[-3:]] == [4000, 4000, 1000]


# ------------------------------------------------------------------ kapan ke HP
def test_forward_rules(client, tg):
    assert not notify.should_forward()  # belum dipasangkan
    pair(client, tg)
    assert notify.should_forward()  # Yuna Desktop tidak menyala
    client.post("/api/telegram/presence", json={"idle_secs": 10}, headers=H)
    assert not notify.should_forward()  # kamu di depan PC
    client.post("/api/telegram/presence", json={"idle_secs": 600}, headers=H)
    assert notify.should_forward()  # PC lama tidak disentuh
    client.patch("/api/telegram/mode", json={"mode": "off"}, headers=H)
    assert not notify.should_forward()
    client.post("/api/telegram/presence", json={"idle_secs": 0}, headers=H)
    client.patch("/api/telegram/mode", json={"mode": "always"}, headers=H)
    assert notify.should_forward()
    assert client.patch("/api/telegram/mode", json={"mode": "kadang"}, headers=H).status_code == 400


def test_desktop_claim_also_forwards_when_away(client, tg):
    from datetime import datetime, timedelta

    pair(client, tg)
    client.post("/api/telegram/presence", json={"idle_secs": 900}, headers=H)
    add_reminder("minum obat", datetime.now().astimezone() - timedelta(seconds=5))
    [r] = client.post("/api/reminders/claim", headers=H).json()["reminders"]
    assert tg.sent[-1]["text"] == "⏰ Waktunya minum obat!"
    client.post("/api/telegram/presence", json={"idle_secs": 3}, headers=H)
    add_reminder("stretching", datetime.now().astimezone() - timedelta(seconds=5))
    client.post("/api/reminders/claim", headers=H)
    assert "stretching" not in tg.sent[-1]["text"]  # kamu di depan PC: cukup Yuna Desktop


def test_backend_delivers_when_desktop_off(client, tg):
    from datetime import datetime, timedelta

    pair(client, tg)
    add_reminder("rapat", datetime.now().astimezone() - timedelta(minutes=10))
    notify.deliver_when_absent()
    assert tg.sent[-1]["text"].startswith("⏰ Maaf telat! Tadi jam")
    n = len(tg.sent)
    notify.deliver_when_absent()  # tidak dikirim dua kali
    assert len(tg.sent) == n


def test_backend_leaves_notices_to_desktop(client, tg):
    from datetime import datetime, timedelta

    pair(client, tg)
    client.post("/api/telegram/presence", json={"idle_secs": 0}, headers=H)
    add_reminder("rapat", datetime.now().astimezone() - timedelta(seconds=5))
    notify.deliver_when_absent()
    assert client.post("/api/reminders/claim", headers=H).json()["reminders"]  # masih untuk Yuna Desktop


def test_inbox_forward_links_phone_chat(client, tg):
    from app.services.mail import reading

    pair(client, tg)
    notify.forward_inbox([{"from_name": "Bu Rina", "subject": "Revisi", "snippet": "Tolong kirim"}], ["9"])
    assert "Bu Rina" in tg.sent[-1]["text"] and "ringkas emailnya" in tg.sent[-1]["text"]
    assert reading._listed[bot.SESSION][0] == ["9"]


def test_texts():
    assert notify.event_text({"title": "Rapat", "start": "2026-12-12T10:00:00+07:00", "minutes_left": 10,
                              "location": "Zoom"}) == "📅 10 menit lagi (10.00): Rapat di Zoom"
    assert notify.mail_text({"status": "sent", "subject": "Hai", "to": ["a@x.test"]}) == '✉️ Email "Hai" ke a@x.test sudah terkirim.'
    assert "gagal" in notify.mail_text({"status": "failed", "subject": "Hai", "to": ["a@x.test"], "error": "x"})


def test_test_message_and_disconnect(client, tg):
    assert client.post("/api/telegram/test", headers=H).status_code == 400
    pair(client, tg)
    assert client.post("/api/telegram/test", headers=H).json() == {"ok": True}
    assert client.delete("/api/telegram/pairing", headers=H).json()["paired"] is False
    assert client.delete("/api/telegram", headers=H).json()["token_set"] is False
    assert store.get()["token"] == ""


def test_new_token_needs_new_pairing(client, tg, monkeypatch):
    pair(client, tg)
    other = "987654321:BBH" + "y" * 32
    monkeypatch.setattr(bot, "_call", lambda token, method, params=None, timeout=15: {"username": "Lain"})
    assert client.put("/api/telegram/token", json={"token": other}, headers=H).json()["paired"] is False


def test_bad_token_rejected_by_telegram(client, monkeypatch):
    from app.services.telegram.store import TelegramError

    def reject(*a, **k):
        raise TelegramError("Token bot ditolak Telegram. Salin ulang dari @BotFather.")

    monkeypatch.setattr(bot, "_call", reject)
    r = client.put("/api/telegram/token", json={"token": TOKEN}, headers=H)
    assert r.status_code == 400 and "ditolak" in r.json()["detail"]
