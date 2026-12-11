"""
"Yuna, tanggal 20 ada gathering kantor jam 7 malam, buatin email ke tim@kantor.com, kirim H-1 jam 9."

Model AI mengurai permintaan itu jadi data (penerima, acara, waktu kirim) dan menulis drafnya.
Yuna membuat pengingat untuk acaranya, menampilkan draf email, lalu BERTANYA dulu: email hanya
dijadwalkan kalau pengguna menjawab "ya" (atau menyetujuinya di Pengaturan → Email).
"""
import json
import logging
import re
import threading
import time
from datetime import datetime

from app.services import profile
from app.services.llm import ProviderError, complete
from app.services.mail import store
from app.services.replies import Reply
from app.services.reminders import add_reminder, describe_time
from app.services.settings_store import get_model_config

logger = logging.getLogger(__name__)

PENDING_S = 30 * 60  # "ya" untuk menjadwalkan masih diterima selama ini

_EMAIL = re.compile(r"\b(?:e-?mail|surel|imel)\b", re.IGNORECASE)
_VERB = re.compile(
    r"\b(?:buat|buatin|buatkan|bikin|bikinin|bikinkan|tulis|tulisin|tuliskan|kirim|kirimin|kirimkan|"
    r"jadwalkan|siapkan|siapin|susun|susunin)\b",
    re.IGNORECASE,
)
_WHEN = re.compile(
    r"@|\bh\s*-\s*\d|\bsebelum(?:nya)?\b|\bbesok\b|\blusa\b|\btanggal\b|\btgl\b|\bjam\b|\bpukul\b|\bdepan\b|"
    r"\b(?:senin|selasa|rabu|kamis|jumat|jum'at|sabtu|minggu)\b",
    re.IGNORECASE,
)
_QUESTION = re.compile(r"^\W*(?:bagaimana|gimana|cara|apa|apakah|kenapa|mengapa|jelaskan|contoh|kok)\b", re.IGNORECASE)

SYSTEM = "Kamu mengubah permintaan pengguna menjadi data email terjadwal. Jawab HANYA dengan satu objek JSON."
PROMPT = """Sekarang: {now} ({weekday}). Zona waktu lokal pengguna.
Nama pengirim: {sender}.

Permintaan pengguna:
\"\"\"{message}\"\"\"

Kembalikan JSON dengan kunci:
- "to": daftar alamat email tujuan PERSIS seperti yang ditulis pengguna. Jangan mengarang alamat; kalau tidak ada, [].
- "event_title": nama acara singkat (mis. "Gathering kantor"), atau null.
- "event_start": waktu acara "YYYY-MM-DDTHH:MM", atau null. Tanpa jam acara, pakai 08:00.
- "send_at": waktu kirim "YYYY-MM-DDTHH:MM". "H-1" = sehari sebelum tanggal acara, "H-2" = dua hari sebelumnya.
  Tanpa jam kirim, pakai 09:00. Tanggal tanpa tahun = tanggal terdekat yang akan datang.
- "subject": subjek email yang jelas.
- "body": isi email lengkap, sopan, dalam bahasa yang diminta (default bahasa Indonesia), sesuai tujuan pengguna,
  diakhiri salam dan nama pengirim. Teks biasa, tanpa markdown.
- "missing": apa yang kurang supaya email bisa dijadwalkan (mis. "alamat email tujuan", "tanggal acara"), atau null."""

_pending: dict[str, tuple[str, float]] = {}
_lock = threading.Lock()

_YES = {"ya", "iya", "iyaa", "yes", "y", "ok", "oke", "okay", "okey", "boleh", "setuju", "gas", "lanjut",
        "jadwalkan", "kirim", "sip", "siap", "yap", "yup", "betul", "benar", "mantap"}
_NO = {"batal", "batalin", "gak", "ga", "nggak", "enggak", "tidak", "jangan", "no", "cancel", "nanti", "skip"}
_FILLER = {"dong", "aja", "saja", "ya", "yuna", "deh", "sih", "kok", "jadi", "dulu", "usah", "emailnya", "drafnya", "itu"}


def is_email_request(message: str) -> bool:
    text = message or ""
    return bool(_EMAIL.search(text) and _VERB.search(text) and _WHEN.search(text) and not _QUESTION.match(text))


def _parse_time(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.astimezone()


def parse_plan(raw: str) -> dict | None:
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    to = data.get("to") if isinstance(data.get("to"), list) else []
    text = lambda key: data.get(key).strip() if isinstance(data.get(key), str) else ""  # noqa: E731
    return {
        "to": [t for t in to if isinstance(t, str)],
        "event_title": text("event_title"),
        "event_start": _parse_time(data.get("event_start")),
        "send_at": _parse_time(data.get("send_at")),
        "subject": text("subject"),
        "body": text("body"),
        "missing": text("missing"),
    }


def _remember_pending(session_id: str | None, email_id: str) -> None:
    if session_id:
        with _lock:
            _pending[session_id] = (email_id, time.monotonic())


def handle_email_request(message: str, session_id: str | None) -> str | None:
    """Permintaan membuat email terjadwal → draf + pertanyaan persetujuan. Selain itu None."""
    if not is_email_request(message):
        return None
    name = profile.who()
    cfg = get_model_config()
    now = store.now()
    account = store.get_account()
    try:
        raw = complete(
            cfg["provider"], cfg["model"], SYSTEM,
            PROMPT.format(
                now=now.strftime("%Y-%m-%dT%H:%M"),
                weekday=["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][now.weekday()],
                sender=account["from_name"] or profile.get_name() or "pengguna",
                message=message[:3000],
            ),
            max_tokens=1500,
        )
    except ProviderError as e:
        return (
            f"Untuk menyusun email aku butuh model AI, tapi sekarang belum bisa dipakai ({e}). "
            "Kamu tetap bisa membuat email terjadwal sendiri di Pengaturan → Email."
        )
    plan = parse_plan(raw)
    if not plan:
        return f"Maaf {name}, aku belum nangkep detail emailnya. Coba sebutkan acaranya, alamat tujuan, dan kapan dikirim ya."
    if not plan["to"]:
        return f"Emailnya mau dikirim ke alamat mana, {name}? Ulangi permintaannya lengkap dengan alamat emailnya ya."
    if not plan["send_at"]:
        return f"Kapan emailnya mau dikirim, {name}? Sebutkan tanggal acara atau waktu kirimnya ya (mis. H-1 jam 9 pagi)."

    lines = []
    event = None
    if plan["event_title"] and plan["event_start"] and plan["event_start"] > now:
        try:
            add_reminder(plan["event_title"], plan["event_start"])
            event = {"title": plan["event_title"], "start": plan["event_start"].isoformat(timespec="minutes")}
            lines.append(f"Aku catat pengingat \"{plan['event_title']}\" {describe_time(plan['event_start'], now)}.")
        except Exception as e:  # pengingat gagal tidak membatalkan drafnya
            logger.warning("Pengingat acara gagal dibuat: %s", e)
    try:
        email = store.add_email(plan["to"], plan["subject"], plan["body"], plan["send_at"], event=event)
    except store.MailError as e:
        return " ".join([*lines, f"Tapi drafnya belum bisa aku buat: {e}"])

    send_at = datetime.fromisoformat(email["send_at"])
    when = describe_time(send_at, now)
    spoken = [f"Draf emailnya sudah siap, {name}: \"{email['subject']}\" ke {_recipients(email['to'])}, aku kirim {when}."]
    if event:
        spoken.append(f"Pengingat {event['title']} juga sudah aku catat.")
    lines.append(f"Ini draf emailnya, akan aku kirim {when}:")
    lines.append("")
    lines.append(f"Ke: {', '.join(email['to'])}")
    lines.append(f"Subjek: {email['subject']}")
    lines.append("")
    lines.append(email["body"])
    lines.append("")
    if store.account_ready():
        _remember_pending(session_id, email["id"])
        lines.append("Jadwalkan pengirimannya? Balas \"ya\" untuk menjadwalkan, atau \"batal\". Drafnya juga bisa diubah di Pengaturan → Email.")
        spoken.append("Isi lengkapnya ada di Pengaturan, Email. Jadwalkan? Jawab ya atau batal.")
    else:
        lines.append(
            "Akun email pengirim belum diatur, jadi drafnya aku simpan dulu. Isi akun Gmail kamu di "
            "Pengaturan → Email, lalu setujui drafnya di sana."
        )
        spoken.append("Akun emailnya belum diatur, jadi drafnya aku simpan dulu di Pengaturan, Email.")
    return Reply("\n".join(lines), " ".join(spoken))


def _recipients(to: list[str]) -> str:
    return to[0] if len(to) == 1 else f"{to[0]} dan {len(to) - 1} lainnya"


def answer_pending(session_id: str | None, message: str) -> str | None:
    """Jawaban "ya" / "batal" untuk draf terakhir. None = bukan jawabannya (pertanyaan dilupakan)."""
    if not session_id:
        return None
    with _lock:
        pending = _pending.pop(session_id, None)
    if not pending or time.monotonic() - pending[1] > PENDING_S:
        return None
    words = re.sub(r"[^\w\s']", " ", message.lower()).split()
    meaningful = [w for w in words if w not in _FILLER]
    name = profile.who()
    if words and (set(words) <= _YES | _FILLER) and (meaningful or "ya" in words):
        try:
            email = store.approve(pending[0])
        except KeyError:
            return "Drafnya sudah tidak ada (mungkin sudah dihapus di Pengaturan)."
        except store.MailError as e:
            return f"Belum bisa aku jadwalkan: {e}"
        if email.get("send_asap"):
            return f"Siap, {name}! Balasan ke {', '.join(email['to'])} aku kirim sebentar lagi."
        when = describe_time(datetime.fromisoformat(email["send_at"]), store.now())
        return f"Siap, {name}! Email ke {', '.join(email['to'])} aku kirim {when}. Kalau berubah pikiran, batalkan di Pengaturan → Email."
    if meaningful and set(meaningful) <= _NO | {"jadi", "usah"} | _FILLER:
        return "Oke, belum aku jadwalkan. Drafnya tetap ada di Pengaturan → Email kalau nanti mau dipakai."
    return None
