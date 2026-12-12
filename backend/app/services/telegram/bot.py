"""
Bot Telegram milik pengguna (dibuat lewat @BotFather; token hanya di komputer ini).

- Long polling getUpdates di thread latar (tidak perlu IP publik atau webhook).
- HP dipasangkan dengan kode sekali pakai: t.me/<bot>?start=<kode>. Hanya chat itu yang dilayani;
  pesan dari orang lain diabaikan, karena siapa pun bisa menemukan bot Telegram.
- Pesan dari HP dijawab Yuna seperti chat biasa (sesi "telegram"), kecuali perintah yang
  menggerakkan PC (buka aplikasi, putar musik): itu hanya dari PC.
"""
import logging
import threading

import httpx

from app.core.config import get_settings
from app.services.telegram import store
from app.services.telegram.store import TelegramError

logger = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/{method}"
POLL_S = 20
MAX_LEN = 4000  # batas Telegram 4096 karakter per pesan
SESSION = "telegram"
HELP = (
    "Aku Yuna 👋 Di sini aku mengirim pengingat, acara kalender, dan email penting saat kamu tidak di depan PC.\n\n"
    "Kamu juga bisa chat denganku seperti biasa, mis.:\n"
    "• besok aku ada acara apa?\n"
    "• ingatkan aku beli susu jam 5 sore\n"
    "• ada email baru? → ringkas nomor 1\n"
    "• briefing pagi dong\n\n"
    "Membuka aplikasi atau memutar musik di PC hanya bisa dari PC."
)

_stop = threading.Event()
_thread: threading.Thread | None = None


def _call(token: str, method: str, params: dict | None = None, timeout: float = 15) -> dict | list:
    """Satu panggilan Bot API (diganti di test)."""
    try:
        res = httpx.post(API.format(token=token, method=method), json=params or {}, timeout=timeout + 10)
        body = res.json()
    except (httpx.HTTPError, ValueError):
        raise TelegramError("Telegram tidak bisa dihubungi. Cek koneksi internet.")
    if not body.get("ok"):
        if res.status_code == 401:
            raise TelegramError("Token bot ditolak Telegram. Salin ulang dari @BotFather.")
        raise TelegramError(f"Telegram menolak permintaan: {body.get('description', res.status_code)}")
    return body["result"]


def bot_username(token: str) -> str:
    return str(_call(token, "getMe").get("username") or "")


def send(text: str) -> bool:
    """Kirim ke HP yang sudah dipasangkan. False kalau belum dipasangkan atau gagal."""
    data = store.get()
    if not (data["token"] and data["chat_id"] and text.strip()):
        return False
    try:
        for start in range(0, len(text), MAX_LEN):
            _call(data["token"], "sendMessage", {"chat_id": data["chat_id"], "text": text[start:start + MAX_LEN],
                                                 "disable_web_page_preview": True})
    except TelegramError as e:
        logger.warning("Pesan Telegram gagal dikirim: %s", e)
        return False
    return True


def _send_to(token: str, chat_id: int, text: str) -> None:
    try:
        _call(token, "sendMessage", {"chat_id": chat_id, "text": text})
    except TelegramError as e:
        logger.warning("Pesan Telegram gagal dikirim: %s", e)


# ------------------------------------------------------------------ pesan masuk
def _from_pc_only(text: str) -> bool:
    from app.services.system_actions import extract_open_target
    from app.services.system_actions.media import extract_play_request

    return bool(extract_open_target(text) or extract_play_request(text))


def chat_reply(text: str) -> str:
    """Jawaban Yuna untuk pesan dari HP (teks lengkap, bukan versi lisan)."""
    if _from_pc_only(text):
        return "Membuka aplikasi atau memutar musik di PC hanya bisa dari PC ya. Dari sini aku bisa bantu yang lain."
    from app.services.chat.orchestrator import chat_stream

    parts, error = [], ""
    for block in "".join(chat_stream(text[:8000], "chat", SESSION)).split("\n\n"):
        event, data = None, []
        for line in block.split("\n"):
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data.append(line[6:])
            elif line == "data:":
                data.append("")
        if event is None and data:
            parts.append("\n".join(data))
        elif event == "error":
            error = "\n".join(data)
    reply = "".join(parts).strip()
    return reply or error or "Maaf, aku belum bisa menjawab sekarang."


def handle_update(update: dict) -> None:
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    text = (message.get("text") or "").strip()
    chat_id = chat.get("id")
    if not text or chat.get("type") != "private" or not isinstance(chat_id, int):
        return
    data = store.get()
    if text.startswith("/start"):
        code = text[6:].strip()
        if code and store.take_pairing_code(code):
            name = (message.get("from") or {}).get("first_name") or chat.get("first_name") or ""
            store.update(chat_id=chat_id, chat_name=str(name)[:60])
            _send_to(data["token"], chat_id, f"Halo{' ' + name if name else ''}! HP ini sudah tersambung ke Yuna. 🎉\n\n{HELP}")
            return
    if chat_id != data["chat_id"]:
        logger.info("Pesan Telegram dari chat lain diabaikan")
        return
    if text in ("/start", "/help", "/bantuan"):
        _send_to(data["token"], chat_id, HELP)
        return
    try:
        _call(data["token"], "sendChatAction", {"chat_id": chat_id, "action": "typing"})
    except TelegramError:
        pass
    try:
        reply = chat_reply(text)
    except Exception:
        logger.exception("Chat dari Telegram gagal")
        reply = "Maaf, ada yang error waktu aku menjawab. Coba lagi ya."
    _send_to(data["token"], chat_id, reply[:MAX_LEN])


def poll_once() -> None:
    data = store.get()
    if not data["token"]:
        return
    updates = _call(data["token"], "getUpdates", {"offset": data["offset"], "timeout": POLL_S,
                                                  "allowed_updates": ["message"]}, timeout=POLL_S)
    for update in updates:
        store.update(offset=int(update.get("update_id", 0)) + 1)
        try:
            handle_update(update)
        except Exception:
            logger.exception("Update Telegram gagal diproses")


# ------------------------------------------------------------------ thread latar
def _loop() -> None:
    from app.services.telegram import notify

    while not _stop.is_set():
        if not store.get()["token"]:
            _stop.wait(3)
            continue
        try:
            poll_once()
        except TelegramError as e:
            logger.warning("Bot Telegram: %s", e)
            _stop.wait(15)
        except Exception:
            logger.exception("Bot Telegram error")
            _stop.wait(15)
        try:
            notify.deliver_when_absent()
        except Exception:
            logger.exception("Notifikasi Telegram error")


def start() -> None:
    global _thread
    if not get_settings().telegram_bot or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="yuna-telegram", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
