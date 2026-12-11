"""
Membuka aplikasi dari chat.

1. Daftar di bawah: nama panggilan populer ("wa", "kalkulator", "code") dan cara membukanya.
2. Selain itu: aplikasi apa pun yang terpasang di Start Menu (lihat installed.py).

Setiap aplikasi di daftar punya beberapa nama panggilan ("vs code", "visual studio code")
dan beberapa cara dibuka: nama program (dicari di PATH / App Paths Windows)
atau protokol URI ("whatsapp:") untuk aplikasi dari Microsoft Store.
Sebelum bilang "sudah dibuka", aplikasinya dipastikan ada dulu.
"""
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass

from app.services.profile import who
from app.services.system_actions.installed import find_installed, launch_installed


@dataclass(frozen=True)
class App:
    label: str                      # nama yang ditampilkan ke user
    aliases: tuple[str, ...]        # nama panggilan (huruf kecil)
    launch: tuple[str, ...]         # nama program atau "skema:" (dicoba berurutan)


APPS: dict[str, App] = {
    "notepad": App("Notepad", ("notepad", "note pad"), ("notepad",)),
    "vscode": App("VS Code", ("vscode", "vs code", "visual studio code", "code"), ("code", "vscode:")),
    "chrome": App("Chrome", ("chrome", "google chrome"), ("chrome",)),
    "edge": App("Edge", ("edge", "microsoft edge", "msedge"), ("msedge", "microsoft-edge:")),
    "explorer": App("File Explorer", ("explorer", "file explorer", "windows explorer", "file manager"), ("explorer",)),
    "spotify": App("Spotify", ("spotify",), ("spotify", "spotify:")),
    "whatsapp": App("WhatsApp", ("whatsapp", "wa", "whatsapp desktop"), ("whatsapp", "whatsapp:")),
    "word": App("Word", ("word", "microsoft word", "ms word"), ("winword",)),
    "excel": App("Excel", ("excel", "microsoft excel", "ms excel"), ("excel",)),
    "powerpoint": App("PowerPoint", ("powerpoint", "microsoft powerpoint", "ms powerpoint", "ppt"), ("powerpnt",)),
    "cmd": App("Command Prompt", ("cmd", "command prompt"), ("cmd",)),
    "powershell": App("PowerShell", ("powershell",), ("powershell",)),
    "terminal": App("Windows Terminal", ("terminal", "windows terminal", "wt"), ("wt",)),
    "calculator": App("Kalkulator", ("kalkulator", "calculator", "calc"), ("calc",)),
    "paint": App("Paint", ("paint", "mspaint", "ms paint"), ("mspaint", "ms-paint:")),
    "taskmgr": App("Task Manager", ("task manager", "taskmgr"), ("taskmgr",)),
    "settings": App("Pengaturan Windows", ("pengaturan windows", "settings windows", "windows settings"),
                    ("ms-settings:",)),
}

# Untuk kompatibilitas: kunci whitelist → app
ALLOWED_APPS = APPS

_ALIASES = {alias: key for key, app in APPS.items() for alias in (key, *app.aliases)}


def find_app(name: str) -> str | None:
    """Nama panggilan → kunci aplikasi di whitelist ("VS Code" → "vscode"), atau None."""
    name = " ".join(name.lower().split())
    if name in _ALIASES:
        return _ALIASES[name]
    if name.endswith("nya") and name[:-3].strip() in _ALIASES:  # "notepadnya"
        return _ALIASES[name[:-3].strip()]
    return None


def app_labels() -> str:
    return ", ".join(app.label for app in APPS.values())


# ------------------------------------------------------------------ menemukan program
def _app_path(program: str) -> str | None:
    """Program terdaftar di App Paths Windows (Chrome, Office, VS Code, ...)."""
    try:
        import winreg
    except ImportError:
        return None
    key = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + program + ".exe"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as k:
                path = os.path.expandvars(winreg.QueryValue(k, None).strip('"'))
            if os.path.isfile(path):
                return path
        except OSError:
            continue
    return None


def _uri_registered(scheme: str) -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme) as k:
            winreg.QueryValueEx(k, "URL Protocol")
        return True
    except (ImportError, OSError):
        return False


def resolve(key: str) -> str | None:
    """Path program / URI untuk membuka aplikasi ini, atau None kalau tidak terpasang."""
    for target in APPS[key].launch:
        if target.endswith(":"):
            if _uri_registered(target[:-1]):
                return target
            continue
        path = _app_path(target)
        if path:
            return path
        found = shutil.which(target)
        # code.cmd dkk. memunculkan jendela console; lebih baik lewat URI kalau ada
        if found and not found.lower().endswith((".cmd", ".bat")):
            return found
    return None


def _launch(target: str) -> None:
    if platform.system() == "Windows":
        os.startfile(target)  # target = program/URI dari whitelist, bukan input user
    else:
        subprocess.Popen([target])


def _open_installed(name: str, label: str | None = None) -> str | None:
    """Buka lewat daftar Start Menu. None kalau tidak ada aplikasi yang cocok."""
    app = find_installed(name)
    if app is None:
        return None
    try:
        launch_installed(app)
    except OSError as e:
        return f"Gagal membuka {label or app.name}: {e}"
    return f"{app.name} sudah aku buka, {who()}."


def open_app(key: str) -> str:
    name = key
    key = find_app(key) or key
    if key not in APPS:
        return _open_installed(name) or f"Aku nggak menemukan aplikasi '{name}' di PC ini, {who()}."
    app = APPS[key]
    target = resolve(key)
    if not target:
        # Mis. aplikasi Store yang tidak terdaftar di App Paths: cari di Start Menu
        return _open_installed(app.label, app.label) or             f"Aku nggak menemukan {app.label} di PC ini, {who()}. Sepertinya belum terpasang."
    try:
        _launch(target)
    except OSError as e:
        return f"Gagal membuka {app.label}: {e}"
    return f"{app.label} sudah aku buka, {who()}."
