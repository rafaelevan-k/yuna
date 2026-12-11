"""Mengirim email terjadwal yang sudah disetujui saat waktunya tiba (thread latar di backend)."""
import logging
import threading
from datetime import datetime, timedelta

from app.core.config import get_settings
from app.services.mail import sender, store

logger = logging.getLogger(__name__)

INTERVAL_S = 20
LATE_LIMIT = timedelta(hours=12)  # lebih telat dari ini (backend mati), tidak dikirim

_stop = threading.Event()
_thread: threading.Thread | None = None


def send_due(at: datetime | None = None) -> list[dict]:
    """Kirim semua yang jatuh tempo. Return email yang diproses (terkirim, gagal, atau terlewat)."""
    due, missed = store.take_due(at or store.now(), LATE_LIMIT)
    account = store.get_account()
    for item in due:
        try:
            sender.send(account, item["to"], item["subject"], item["body"], item.get("in_reply_to"))
            store.finish(item["id"], None)
            logger.info("Email terjadwal terkirim ke %s", ", ".join(item["to"]))
        except store.MailError as e:
            store.finish(item["id"], str(e))
            logger.warning("Email terjadwal gagal: %s", e)
    return due + missed


def _loop() -> None:
    while not _stop.wait(INTERVAL_S):
        try:
            send_due()
        except Exception:
            logger.exception("Penjadwal email error")


def start() -> None:
    global _thread
    if not get_settings().mail_scheduler or (_thread and _thread.is_alive()):
        return
    store.recover_interrupted()
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="yuna-mail", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
