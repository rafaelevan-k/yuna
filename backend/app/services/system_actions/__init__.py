"""Aksi di komputer user: membuka aplikasi (whitelist) dan file/folder yang aman."""
import os
import re

from app.services.system_actions.apps import open_app
from app.services.system_actions.permissions import TargetKind, classify_target

_OPEN_COMMAND = re.compile(
    r"^\s*(?:yuna[,\s]+)?(?:tolong\s+)?(buka|bukain|open|jalankan|run)\s+(.+)$",
    flags=re.IGNORECASE,
)


def extract_open_target(text: str) -> str | None:
    """
    Hanya kalau kalimat DIAWALI kata perintah ("buka notepad", "open D:\\Folder"),
    supaya "aku lagi open-minded" atau "cara run laravel?" tidak terpicu.
    """
    match = _OPEN_COMMAND.match(text.strip())
    return match.group(2).strip() if match else None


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
    target = extract_open_target(message)
    return open_target(target) if target else None


__all__ = ["extract_open_target", "handle_open_command", "open_target", "classify_target", "TargetKind"]
