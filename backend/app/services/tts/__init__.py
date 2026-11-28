"""Text-to-speech: membersihkan teks, memilih engine, mengelola file audio."""
import hashlib
import logging
import os
import re
from pathlib import Path

from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.services.tts.engines import TTS_ENGINES

logger = logging.getLogger(__name__)

MAX_TTS_CHARS = 2500
KEEP_FILES = 20


class TTSError(Exception):
    pass


def clean_text_for_tts(text: str) -> str:
    """Buang markdown/kode/URL supaya yang dibacakan hanya kalimatnya."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)      # blok kode
    text = re.sub(r"`([^`]*)`", r"\1", text)                     # inline code
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)       # [teks](url)
    text = re.sub(r"https?://\S+", " ", text)                    # URL
    text = re.sub(r"^\s*([#>\-*+]|\d+\.)\s+", "", text, flags=re.MULTILINE)  # heading/list/quote
    text = re.sub(r"[*_~|#<>\[\]{}\\]", "", text)                # simbol markdown
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_TTS_CHARS]


def _cleanup_old_files(directory: Path) -> None:
    files = sorted(directory.glob("*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[KEEP_FILES:]:
        old.unlink(missing_ok=True)


async def synthesize(text: str, engine: str, voice: str) -> str:
    """
    Buat file audio, return nama filenya (di data/tts).
    Teks + engine + suara yang sama dipakai ulang (cache), tidak dibuat ulang.
    """
    clean = clean_text_for_tts(text)
    if not clean:
        raise TTSError("Tidak ada teks yang bisa dibacakan.")
    if engine not in TTS_ENGINES:
        raise TTSError(f"Engine TTS '{engine}' tidak dikenal.")

    out_dir = get_settings().tts_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"{engine}|{voice}|{clean}".encode("utf-8")).hexdigest()[:32]
    output = out_dir / f"{digest}{TTS_ENGINES[engine]['ext']}"
    if output.exists() and output.stat().st_size > 0:
        os.utime(output)  # tandai baru dipakai supaya tidak ikut dibersihkan
        return output.name

    try:
        if engine == "edge":
            from app.services.tts import edge
            await edge.synthesize(clean, voice, output)
        else:
            from app.services.tts import coqui
            await run_in_threadpool(coqui.synthesize, clean, voice, output)
    except ImportError as e:
        raise TTSError(f"Engine '{engine}' belum terpasang: {e.name or e}. Lihat README.") from e
    except Exception as e:
        logger.exception("TTS gagal")
        output.unlink(missing_ok=True)
        raise TTSError(f"TTS gagal: {e}") from e

    _cleanup_old_files(out_dir)
    return output.name
