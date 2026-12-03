"""
Aturan izin untuk perintah "buka / open / jalankan / run".

- Aplikasi: nama panggilan di ALLOWED_APPS, atau aplikasi yang terpasang di Start Menu
  (dibuka seperti klik ikonnya; skrip, dokumen, dan uninstaller tidak ikut).
- Path boleh dibuka kalau benar-benar ada dan BUKAN file yang bisa
  mengeksekusi kode (exe, bat, ps1, lnk, dll). Folder selalu boleh.
- Selain itu: bukan perintah buka (biarkan LLM menjawab).
"""
import os
from enum import Enum
from pathlib import Path

from app.services.system_actions.apps import find_app
from app.services.system_actions.folders import known_folder
from app.services.system_actions.installed import find_installed

# Ekstensi yang kalau dibuka dengan os.startfile akan MENJALANKAN sesuatu.
BLOCKED_EXTENSIONS = {
    ".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".psd1",
    ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
    ".msi", ".msp", ".scr", ".cpl", ".lnk", ".url", ".reg",
    ".jar", ".py", ".pyw", ".appref-ms", ".application", ".msc",
}


class TargetKind(str, Enum):
    APP = "APP"
    PATH = "PATH"
    DENIED = "DENIED"
    NONE = "NONE"


def is_app_name(target: str) -> bool:
    """Tanpa slash/backslash/titik dua → dianggap nama aplikasi."""
    return not any(sep in target for sep in ("\\", "/", ":"))


def classify_target(target: str) -> tuple[TargetKind, str]:
    """
    Return (kind, value):
    - (APP, nama_app)       → app ada di whitelist
    - (PATH, path_absolut)  → path ada & aman dibuka
    - (DENIED, alasan)      → jelas perintah buka, tapi tidak diizinkan
    - (NONE, "")            → bukan target yang dikenali
    """
    target = target.strip().strip('"').strip("'").rstrip("?.!")
    if not target:
        return TargetKind.NONE, ""

    if is_app_name(target):
        if app := find_app(target):
            return TargetKind.APP, app
        if folder := known_folder(target):
            return TargetKind.PATH, folder
        if find_installed(target):
            return TargetKind.APP, target
        return TargetKind.NONE, ""

    try:
        path = Path(os.path.expandvars(os.path.expanduser(target))).resolve()
    except (OSError, ValueError):
        return TargetKind.DENIED, "Path tidak valid."

    if not path.exists():
        return TargetKind.DENIED, f"Path '{target}' tidak ditemukan."

    if path.is_file() and path.suffix.lower() in BLOCKED_EXTENSIONS:
        return TargetKind.DENIED, (
            f"Demi keamanan, aku tidak menjalankan file '{path.suffix}' "
            "dari chat. Buka sendiri lewat Explorer ya."
        )

    return TargetKind.PATH, str(path)
