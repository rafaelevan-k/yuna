"""
Semua aplikasi yang terpasang di PC, diambil dari daftar Start Menu Windows (Get-StartApps).

Isinya aplikasi biasa, aplikasi Microsoft Store, game Steam, dan web app Chrome. Setiap entri
dibuka lewat shell:AppsFolder, sama seperti mengklik ikonnya di Start Menu, jadi aplikasi baru
tidak perlu ditambahkan satu per satu.

Yang tidak ikut: link website, dokumentasi/readme, uninstaller, dan skrip (.bat dll.).
"""
import difflib
import json
import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)

CACHE_S = 10 * 60      # daftar aplikasi dibaca ulang tiap 10 menit
REFRESH_ON_MISS_S = 30  # nama tidak ketemu → baca ulang (mungkin baru di-install), paling sering tiap 30 detik

# Bukan aplikasi: dokumen, link, atau skrip yang menjalankan sesuatu
_SKIP_EXT = (".txt", ".chm", ".pdf", ".htm", ".html", ".url", ".ini", ".bat", ".cmd", ".ps1", ".vbs", ".reg")
_SKIP_NAME = re.compile(
    r"\b(uninstall|uninstaller|readme|read me|license|documentation|docs?|manuals?|help|faq|faqs|"
    r"release notes|what is new|website|web site|online forum|reference|samples?)\b",
    flags=re.IGNORECASE,
)


# Satu kata umum seperti ini tidak cukup untuk menebak aplikasinya ("buka data" ≠ "ODBC Data Sources")
_GENERIC = {
    "data", "file", "files", "folder", "app", "apps", "web", "tools", "tool", "center", "control", "panel",
    "command", "prompt", "system", "windows", "microsoft", "update", "check", "start", "stop", "manager",
    "settings", "sources", "client", "launcher", "studio", "editor", "player", "database", "online",
}


@dataclass(frozen=True)
class InstalledApp:
    name: str
    app_id: str


_cache: list[InstalledApp] | None = None
_loaded_at = 0.0
_lock = threading.Lock()


def _usable(name: str, app_id: str) -> bool:
    if not name or not app_id:
        return False
    lower = app_id.lower()
    if lower.startswith(("http://", "https://")) or lower.endswith(_SKIP_EXT):
        return False
    # "Docs" & "Sheets" (web app Google) tetap boleh; yang dibuang dokumentasi seperti "Node.js documentation"
    return not (_SKIP_NAME.search(name) and len(name.split()) > 1)


def _read_start_apps() -> list[InstalledApp]:
    if os.name != "nt":
        return []
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(out.stdout.decode("utf-8", errors="replace") or "[]")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        logger.warning("Gagal membaca daftar aplikasi: %s", e)
        return []
    if isinstance(data, dict):
        data = [data]
    apps = [InstalledApp(str(d.get("Name") or "").strip(), str(d.get("AppID") or "").strip()) for d in data]
    return [a for a in apps if _usable(a.name, a.app_id)]


def installed_apps(refresh: bool = False) -> list[InstalledApp]:
    global _cache, _loaded_at
    with _lock:
        if refresh or _cache is None or time.monotonic() - _loaded_at > CACHE_S:
            _cache = _read_start_apps()
            _loaded_at = time.monotonic()
        return _cache


# ------------------------------------------------------------------ mencocokkan nama
def _norm(text: str) -> str:
    text = re.sub(r"\s*\(\d+\)$", "", text)  # "YouTube (1)" → "YouTube"
    return " ".join(re.findall(r"[0-9a-z+#]+", text.lower()))


def _score(query: str, app: InstalledApp) -> float:
    """Makin besar makin cocok; 0 = tidak cocok."""
    name = _norm(app.name)
    if not name:
        return 0
    extra = len(name.split()) - len(query.split())
    if name == query:
        return 100 - (1 if re.search(r"\(\d+\)$", app.name) else 0)  # yang tanpa "(1)" lebih dulu
    words = query.split()
    # Satu kata pendek/umum ("vs", "file") hanya cocok kalau namanya persis sama
    if len(words) == 1 and (len(query) < 3 or query in _GENERIC):
        return 0
    if name.startswith(query + " "):
        return 80 - extra                                           # "genshin" → "Genshin Impact"
    if set(words) <= set(name.split()):
        return 60 - extra                                           # "control panel nvidia", "teams"
    if len(query) >= 4 and name.replace(" ", "").startswith(query.replace(" ", "")):
        return 50                                                   # "vroid" → "VRoidStudio 2.17.0"
    if len(query) >= 4 and difflib.SequenceMatcher(None, query, name).ratio() >= 0.85:
        return 40                                                   # salah ketik: "discrod"
    return 0


MAX_OPTIONS = 5
SIMILAR = 5  # selisih skor yang dianggap "sama cocoknya"


def _ranked(query: str, apps: list[InstalledApp]) -> list[tuple[float, InstalledApp]]:
    """Aplikasi yang cocok, paling cocok dulu. Nama kembar ("YouTube" & "YouTube (1)") hanya sekali."""
    scored = sorted(((s, -i, a) for i, a in enumerate(apps) if (s := _score(query, a)) > 0), reverse=True)
    seen, out = set(), []
    for s, _, a in scored:
        if _norm(a.name) not in seen:
            seen.add(_norm(a.name))
            out.append((s, a))
    return out


def _lookup(name: str) -> list[tuple[float, InstalledApp]]:
    query = _norm(name)
    if len(query) < 2:
        return []
    ranked = _ranked(query, installed_apps())
    if not ranked and time.monotonic() - _loaded_at >= REFRESH_ON_MISS_S:
        ranked = _ranked(query, installed_apps(refresh=True))  # mungkin baru di-install
    return ranked


def find_installed(name: str) -> InstalledApp | None:
    """'valorant' / 'genshin' / 'nvidia control panel' → aplikasi terpasang yang paling cocok."""
    ranked = _lookup(name)
    return ranked[0][1] if ranked else None


def match_installed(name: str) -> list[InstalledApp]:
    """
    [] = tidak ada; [app] = jelas yang mana; lebih dari satu = sama cocoknya, tanya Revs dulu.
    Nama yang persis sama selalu langsung dipilih ("visual studio 2022"), tapi "visual studio"
    cocok sama baiknya dengan Visual Studio 2022, Visual Studio Code, dan Visual Studio Installer.
    """
    ranked = _lookup(name)
    if not ranked:
        return []
    top = ranked[0][0]
    if top >= 99:
        return [ranked[0][1]]
    return [a for s, a in ranked if s >= top - SIMILAR][:MAX_OPTIONS]


def launch_installed(app: InstalledApp) -> None:
    # Sama seperti klik di Start Menu. AppID berasal dari Windows, bukan dari teks user.
    os.startfile(f"shell:AppsFolder\\{app.app_id}")
