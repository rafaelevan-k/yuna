"""Folder umum user ("buka folder downloads") → path aslinya, termasuk yang dipindah ke OneDrive."""
import os
from pathlib import Path

# nama panggilan → (nilai di registry "User Shell Folders", nama folder default)
_FOLDERS = {
    "downloads": ("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads"),
    "documents": ("Personal", "Documents"),
    "desktop": ("Desktop", "Desktop"),
    "pictures": ("My Pictures", "Pictures"),
    "music": ("My Music", "Music"),
    "videos": ("My Video", "Videos"),
}
_ALIASES = {
    "download": "downloads", "downloads": "downloads", "unduhan": "downloads",
    "document": "documents", "documents": "documents", "dokumen": "documents", "my documents": "documents",
    "desktop": "desktop",
    "pictures": "pictures", "picture": "pictures", "gambar": "pictures", "foto": "pictures",
    "music": "music", "musik": "music",
    "videos": "videos", "video": "videos",
}


def _registry_path(value: str) -> str | None:
    try:
        import winreg
        key = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return os.path.expandvars(winreg.QueryValueEx(k, value)[0])
    except (ImportError, OSError):
        return None


def known_folder(name: str) -> str | None:
    """"downloads" / "folder dokumen" → path folder itu kalau ada, selain itu None."""
    name = " ".join(name.lower().split())
    name = name.removeprefix("folder ").strip()
    key = _ALIASES.get(name)
    if not key:
        return None
    reg_value, default = _FOLDERS[key]
    for candidate in (_registry_path(reg_value), Path.home() / default, Path.home() / "OneDrive" / default):
        if candidate and Path(candidate).is_dir():
            return str(Path(candidate))
    return None
