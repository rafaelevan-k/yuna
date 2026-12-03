"""
Memutar lagu di aplikasi Apple Music (Windows).

Link musics:// hanya membuka halaman lagunya, tidak memutar. Jadi setelah halamannya terbuka,
apple_music_play.ps1 menekan 'Play "<judul>"' di menu baris lagu itu lewat UI Automation.
"""
import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

SCRIPT = Path(__file__).with_name("apple_music_play.ps1")
TIMEOUT = 35  # Apple Music yang baru dibuka butuh beberapa detik sampai halamannya tampil


def play_track(title: str) -> bool:
    """True kalau Apple Music benar-benar memutar lagu berjudul `title` dari halaman yang terbuka."""
    if os.name != "nt" or not title:
        return False
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT)],
            env={**os.environ, "YUNA_TRACK": title},
            capture_output=True, timeout=TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.warning("Gagal memutar di Apple Music: %s", e)
        return False
    if done.returncode != 0:
        logger.info("Apple Music tidak memutar %r (kode %s)", title, done.returncode)
    return done.returncode == 0
