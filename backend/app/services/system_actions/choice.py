"""
"Yang mana, Revs?" — Yuna bertanya dulu daripada menebak.

Dipakai untuk:
- "buka visual studio": Visual Studio 2022, Visual Studio Code, atau Visual Studio Installer?
- "setel lagu X": diputar di Spotify, Apple Music, atau YouTube?

Pilihannya disimpan per sesi chat dan dijawab di pesan berikutnya: nomor ("2", "yang kedua"),
sebagian nama ("code", "di spotify aja"), atau "batal". Jawaban lain dianggap pesan biasa
dan pertanyaannya dilupakan.
"""
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from app.services.profile import name_words, who
from app.services.system_actions import installed
from app.services.system_actions.installed import InstalledApp, _norm

PENDING_S = 5 * 60  # pertanyaan kedaluwarsa setelah 5 menit


@dataclass(frozen=True)
class Option:
    label: str                    # yang ditampilkan ke Revs
    run: Callable[[], str]        # dijalankan saat dipilih; mengembalikan balasan Yuna
    aliases: tuple[str, ...] = field(default=())  # nama lain yang dianggap memilih ini ("yt")


@dataclass(frozen=True)
class _Question:
    options: list[Option]
    question: str
    cancelled: str
    asked_at: float


_pending: dict[str, _Question] = {}
_lock = threading.Lock()

_ORDINALS = {
    "pertama": 1, "satu": 1, "kesatu": 1, "kedua": 2, "dua": 2, "ketiga": 3, "tiga": 3,
    "keempat": 4, "empat": 4, "kelima": 5, "lima": 5, "terakhir": -1,
}
_FILLER = {
    "yang", "yg", "nomor", "no", "nomer", "opsi", "pilihan", "pilih", "buka", "bukain", "bukakan", "open",
    "aja", "saja", "dong", "deh", "itu", "ya", "yah", "yuna", "revs", "tolong", "aplikasi", "app", "the",
    "aku", "mau", "kalau", "kalo", "sih", "nah", "di", "pakai", "pake", "lewat", "dari", "via", "putar",
    "puterin", "putarin", "setel", "setelin", "play", "lagunya", "videonya",
}
_CANCEL = {
    "batal", "batalin", "gak jadi", "ga jadi", "nggak jadi", "enggak jadi", "tidak jadi", "gajadi",
    "cancel", "nevermind", "never mind", "gak usah", "ga usah", "nggak usah", "tidak usah", "nggak", "gak",
}


def ask(
    session_id: str | None,
    options: list[Option],
    question: str | None = None,
    cancelled: str = "Oke, nggak jadi aku buka.",
) -> str:
    """Simpan pilihannya (kalau ada sesi) dan kembalikan pertanyaan untuk pengguna."""
    question = question or f"Ada beberapa yang mirip, {who()}. Maksudnya yang mana?"
    if session_id:
        with _lock:
            _pending[session_id] = _Question(options, question, cancelled, time.monotonic())
    listed = "\n".join(f"{i}. {o.label}" for i, o in enumerate(options, 1))
    return f"{question}\n{listed}\n\nBalas nomor atau namanya ya."


def app_options(apps: list[InstalledApp]) -> list[Option]:
    """Pilihan untuk aplikasi yang namanya mirip."""
    def opener(app: InstalledApp) -> Callable[[], str]:
        def run() -> str:
            try:
                installed.launch_installed(app)
            except OSError as e:
                return f"Gagal membuka {app.name}: {e}"
            return f"{app.name} sudah aku buka, {who()}."
        return run

    return [Option(a.name, opener(a)) for a in apps]


def _take(session_id: str) -> _Question | None:
    with _lock:
        item = _pending.pop(session_id, None)
    if item is None or time.monotonic() - item.asked_at > PENDING_S:
        return None
    return item


def _names(option: Option) -> list[set[str]]:
    return [set(_norm(n).split()) for n in (option.label, *option.aliases)]


def _pick(answer: str, options: list[Option]) -> list[Option]:
    """Pilihan yang dimaksud jawaban ini: [satu] = jelas, beberapa = masih ambigu, [] = bukan jawaban."""
    filler = _FILLER | name_words()
    words = [w for w in _norm(answer).split() if w not in filler]
    if not words:
        return []
    if len(words) == 1:
        n = _ORDINALS.get(words[0]) or (int(words[0]) if re.fullmatch(r"[1-9]", words[0]) else 0)
        if n == -1:
            return [options[-1]]
        if 1 <= n <= len(options):
            return [options[n - 1]]
    query = " ".join(words)
    exact = [o for o in options if query in (_norm(n) for n in (o.label, *o.aliases))]
    if exact:
        return exact[:1]
    return [o for o in options if any(set(words) <= names for names in _names(o))]


def answer_pending(session_id: str | None, message: str) -> str | None:
    """
    Jawaban untuk pertanyaan "yang mana?" sebelumnya. None kalau tidak ada pertanyaan,
    atau pesan ini bukan jawabannya (pesan diproses seperti biasa).
    """
    if not session_id:
        return None
    pending = _take(session_id)
    if not pending:
        return None
    text = " ".join(message.lower().strip(" .!?").split())
    if text in _CANCEL:
        return pending.cancelled
    picked = _pick(message, pending.options)
    if len(picked) > 1:  # "yang visual studio" → masih beberapa, tanya lagi
        return ask(session_id, picked, pending.question, pending.cancelled)
    if not picked:
        return None
    return picked[0].run()
