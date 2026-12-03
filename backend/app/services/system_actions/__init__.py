"""Aksi di komputer user: membuka aplikasi (whitelist), file/folder yang aman, dan memutar lagu/video."""
import os
import re

from app.services.system_actions.apps import open_app
from app.services.system_actions.media import extract_play_request, media_from_open_target, play
from app.services.system_actions.permissions import TargetKind, classify_target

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
    while len(words) > 1 and clean(words[-1]) in _TRAILING_WORDS:
        words.pop()
    return " ".join(words).strip().rstrip(",.!?;:")


def _command_target(text: str) -> str | None:
    match = _OPEN_COMMAND.match(text.strip())
    return match.group(2).strip() if match else None


def extract_open_target(text: str) -> str | None:
    """
    Hanya kalau kalimat DIAWALI kata perintah ("buka notepad", "tolong bukain chrome dong",
    "open D:\Folder"), supaya "aku lagi open-minded" atau "cara run laravel?" tidak terpicu.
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


def handle_open_command(message: str) -> str | None:
    raw = _command_target(message)
    if not raw:
        return None
    if media := media_from_open_target(raw):  # "buka lagu ...", "buka video ..."
        return play(media)
    target = _strip_words(raw)
    kind, _ = classify_target(target)
    # Path yang memang diakhiri kata seperti "ya" ("D:\Arsip ya") tetap dicoba apa adanya
    if kind is TargetKind.DENIED and target != raw.rstrip("?.!") and classify_target(raw)[0] is TargetKind.PATH:
        target = raw
    return open_target(target)


def handle_play_command(message: str) -> str | None:
    """'putar lagu X', 'play X di youtube', 'setelin video X dong' → putar. Selain itu None."""
    req = extract_play_request(message)
    return play(req) if req else None


def handle_command(message: str) -> str | None:
    """Perintah yang dijalankan sistem tanpa model: buka sesuatu, atau putar lagu/video."""
    return handle_open_command(message) or handle_play_command(message)


__all__ = ["extract_open_target", "handle_command", "handle_open_command", "handle_play_command", "open_target", "classify_target", "TargetKind"]
