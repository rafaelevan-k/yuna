"""Kirim satu email lewat SMTP (Gmail: smtp.gmail.com:465 dengan App Password)."""
import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from app.core.config import get_settings
from app.services.mail.store import MailError

TIMEOUT = 20


def build_message(account: dict, to: list[str], subject: str, body: str, in_reply_to: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((account["from_name"], account["address"])) if account["from_name"] else account["address"]
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=account["address"].rsplit("@", 1)[-1])
    if in_reply_to:  # balasan masuk ke utas email aslinya
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(body)
    return msg


def send(account: dict, to: list[str], subject: str, body: str, in_reply_to: str | None = None) -> None:
    """Kirim sekarang. Error dilempar sebagai MailError dengan pesan yang bisa dibaca pengguna."""
    if not account.get("address") or not account.get("app_password"):
        raise MailError("Akun email pengirim belum diatur.")
    settings = get_settings()
    msg = build_message(account, to, subject, body, in_reply_to)
    try:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT, context=ssl.create_default_context()) as smtp:
            smtp.login(account["address"], account["app_password"])
            smtp.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise MailError("Login ke Gmail gagal. Cek alamat email dan App Password-nya (bukan password Google biasa).")
    except smtplib.SMTPRecipientsRefused:
        raise MailError("Alamat tujuan ditolak server email.")
    except (smtplib.SMTPException, OSError, socket.timeout) as e:
        raise MailError(f"Email gagal dikirim: {e}")
