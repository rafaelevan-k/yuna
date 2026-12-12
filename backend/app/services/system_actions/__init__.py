"""Aksi di komputer user: membuka aplikasi (whitelist), file/folder yang aman, dan memutar lagu/video."""
import os
import re

from app.services.profile import name_words, who
from app.services.reminders import handle_reminder_command
from app.services.system_actions import choice
from app.services.system_actions.apps import find_app, open_app
from app.services.system_actions.folders import known_folder
from app.services.system_actions.installed import match_installed
from app.services.system_actions.media import PlayRequest, extract_play_request, media_from_open_target, play, play_options
from app.services.system_actions.permissions import TargetKind, classify_target, is_app_name

_OPEN_COMMAND = re.compile(
    r"^\s*(?:(?:hai|hei|hey|halo|yuna|tolong|coba|bisa|bisakah|please|pls|plis|minta|aku|mau|ingin|pengen|pengin)[\s,]+)*"
    r"(buka|bukain|bukakan|open|jalankan|jalanin|run|launch)\s+(.+)$",
    flags=re.IGNORECASE | re.DOTALL,
)
# Kata tambahan yang bukan bagian nama aplikasi/path: "buka notepad yuna", "bukain chrome dong"
_LEADING_WORDS = {"aplikasi", "app", "aplikasinya", "program", "folder", "file", "si"}
_TRAILING_WORDS = {
    "yuna", "dong", "donk", "ya", "yah", "yaa", "yuk", "deh", "sih", "please", "pls", "plis",
    "sekarang", "dulu", "aja", "saja", "ga", "gak", "nggak", "ngga", "gk", "kah", "bentar",
    "sebentar", "cepat", "cepet", "buat", "untuk", "aku", "untukku", "tolong", "revs",
}


def _strip_words(target: str) -> str:
    words = target.split()
    clean = lambda w: w.lower().strip(",.!?;:")  # noqa: E731
    while len(words) > 1 and clean(words[0]) in _LEADING_WORDS:
        words.pop(0)
    trailing = _TRAILING_WORDS | name_words()  # "buka notepad, Dimas"
    while len(words) > 1 and clean(words[-1]) in trailing:
        words.pop()
    return " ".join(words).strip().rstrip(",.!?;:")


def _command_target(text: str) -> str | None:
    match = _OPEN_COMMAND.match(text.strip())
    return match.group(2).strip() if match else None


def extract_open_target(text: str) -> str | None:
    """
    Hanya kalau kalimat DIAWALI kata perintah ("buka notepad", "tolong bukain chrome dong",
    "open D:\\Folder"), supaya "aku lagi open-minded" atau "cara run laravel?" tidak terpicu.
    Kata sapaan/penutup ("yuna", "dong", "ya") dan "aplikasi"/"folder" dibuang.
    """
    target = _command_target(text)
    return _strip_words(target) if target else None


def open_target(target: str) -> str | None:
    """
    Buka aplikasi/path. Return None kalau target bukan sesuatu yang bisa
    dibuka, supaya pesan diteruskan ke alur chat biasa.
    """
    kind, value = classify_target(target)
    if kind is TargetKind.NONE:
        return None
    if kind is TargetKind.DENIED:
        return value
    if kind is TargetKind.APP:
        return open_app(value)
    try:
        os.startfile(value)  # hanya file data / folder, sudah difilter
        return f"Berhasil membuka: {value}"
    except Exception as e:
        return f"Gagal membuka: {e}"


def handle_open_command(message: str, session_id: str | None = None) -> str | None:
    raw = _command_target(message)
    if not raw:
        return None
    if media := media_from_open_target(raw):  # "buka lagu ...", "buka video ..."
        return play_or_ask(media, session_id)
    target = _strip_words(raw)
    # "buka visual studio": beberapa aplikasi sama cocoknya → tanya dulu, jangan menebak
    if is_app_name(target) and not find_app(target) and not known_folder(target):
        options = match_installed(target)
        if len(options) > 1:
            return choice.ask(session_id, choice.app_options(options))
    kind, _ = classify_target(target)
    # Path yang memang diakhiri kata seperti "ya" ("D:\Arsip ya") tetap dicoba apa adanya
    if kind is TargetKind.DENIED and target != raw.rstrip("?.!") and classify_target(raw)[0] is TargetKind.PATH:
        target = raw
    return open_target(target)


def play_or_ask(req: PlayRequest, session_id: str | None = None) -> str:
    """Tempat memutarnya belum disebut dan ada beberapa pilihan → tanya dulu; selain itu langsung putar."""
    options = play_options(req)
    if options:
        return choice.ask(session_id, options, f"Mau aku putar \"{req.query}\" di mana, {who()}?",
                          "Oke, nggak jadi aku putar.")
    return play(req)


def handle_play_command(message: str, session_id: str | None = None) -> str | None:
    """'putar lagu X', 'play X di youtube', 'setelin video X dong' → putar (atau tanya di mana). Selain itu None."""
    req = extract_play_request(message)
    return play_or_ask(req, session_id) if req else None


def handle_command(message: str, session_id: str | None = None) -> str | None:
    """
    Perintah yang ditangani sistem sendiri: jawaban untuk "yang mana?" / "jadwalkan emailnya?",
    email terjadwal, pengingat, briefing, buka sesuatu, atau putar lagu/video. None = lanjut ke model.
    """
    # import di sini: mail/briefing → llm → prompts → modul ini
    from app.services.briefing import handle_briefing_command
    from app.services.gcal.assistant import handle_calendar_command
    from app.services.mail import drafting, reading

    reply = choice.answer_pending(session_id, message)
    if reply is None:
        reply = drafting.answer_pending(session_id, message)  # "ya" untuk menjadwalkan draf email
    if reply is not None:
        return reply
    # Email dulu: "tgl 20 ada gathering, buatin email ke …" juga mirip perintah pengingat
    if (reply := drafting.handle_email_request(message, session_id)) is not None:
        return reply
    if (reply := reading.handle_inbox_command(message, session_id)) is not None:  # "ada email baru?"
        return reply
    if (reply := handle_calendar_command(message, session_id)) is not None:  # sebelum pengingat: "tambahkan rapat jam 2"
        return reply
    if (reply := handle_reminder_command(message)) is not None:
        return reply
    if (reply := handle_briefing_command(message)) is not None:
        return reply
    return handle_open_command(message, session_id) or handle_play_command(message, session_id)


__all__ = ["extract_open_target", "handle_command", "handle_open_command", "handle_play_command", "open_target", "classify_target", "TargetKind"]
