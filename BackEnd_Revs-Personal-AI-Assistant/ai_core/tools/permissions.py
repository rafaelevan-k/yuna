"""
Aturan izin untuk perintah "buka / open / jalankan / run".

Prinsip:
- Aplikasi HANYA boleh dari whitelist ALLOWED_APPS (lihat open_app.py).
- Path boleh dibuka kalau benar-benar ada di disk dan BUKAN file yang bisa
  mengeksekusi kode (exe, bat, ps1, lnk, dll). Folder selalu boleh.
- Selain itu ditolak / dianggap bukan perintah buka.
"""
import os
from pathlib import Path

from ai_core.tools.open_app import ALLOWED_APPS

# Ekstensi yang kalau dibuka dengan os.startfile akan MENJALANKAN sesuatu.
BLOCKED_EXTENSIONS = {
    ".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".psd1",
    ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
    ".msi", ".msp", ".scr", ".cpl", ".lnk", ".url", ".reg",
    ".jar", ".py", ".pyw", ".appref-ms", ".application", ".msc",
}


def is_app_name(target: str) -> bool:
    """Tanpa slash/backslash/titik dua → dianggap nama aplikasi."""
    return not any(sep in target for sep in ("\\", "/", ":"))


def classify_target(target: str) -> tuple[str, str]:
    """
    Kembalikan (kind, value):
    - ("APP", nama_app)        → app ada di whitelist
    - ("PATH", path_absolut)   → path ada & aman dibuka
    - ("DENIED", alasan)       → jelas perintah buka, tapi tidak diizinkan
    - ("NONE", "")             → bukan target yang dikenali (biarkan LLM menjawab)
    """
    target = target.strip().strip('"').strip("'").rstrip("?.!")
    if not target:
        return "NONE", ""

    if is_app_name(target):
        if target.lower() in ALLOWED_APPS:
            return "APP", target.lower()
        return "NONE", ""

    try:
        path = Path(os.path.expandvars(os.path.expanduser(target))).resolve()
    except (OSError, ValueError):
        return "DENIED", "Path tidak valid."

    if not path.exists():
        return "DENIED", f"Path '{target}' tidak ditemukan."

    if path.is_file() and path.suffix.lower() in BLOCKED_EXTENSIONS:
        return "DENIED", (
            f"Demi keamanan, aku tidak menjalankan file '{path.suffix}' "
            "dari chat. Buka sendiri lewat Explorer ya."
        )

    return "PATH", str(path)


def check_permission(target: str) -> tuple[bool, str]:
    """Kompatibilitas lama: (allowed, kind_or_reason)."""
    kind, value = classify_target(target)
    if kind in ("APP", "PATH"):
        return True, kind
    return False, value or "Target tidak dikenali."
