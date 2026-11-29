"""
Text-to-speech: membersihkan teks, memilih engine, mengelola file audio.

Alur (supaya suara cepat mulai, bahkan untuk jawaban panjang):
1. prepare()      → validasi teks, cek cache. Kalau belum ada, simpan "job".
2. stream_audio() → Edge TTS: potongan MP3 dialirkan ke browser sambil disimpan
                    ke cache. Coqui / AivisSpeech (tidak bisa streaming): file
                    dibuat utuh dulu (AivisSpeech: diterjemahkan ke Jepang dulu).
Teks + engine + suara yang sama selalu dipakai ulang dari cache.
"""
import hashlib
import logging
import os
import re
from collections import OrderedDict
from pathlib import Path
from typing import AsyncIterator

from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.services.tts.engines import TTS_ENGINES

logger = logging.getLogger(__name__)

MAX_TTS_CHARS = 6000
KEEP_FILES = 20
MAX_PENDING_JOBS = 50

# id → (teks bersih, engine, suara) untuk audio yang belum dibuat
_jobs: "OrderedDict[str, tuple[str, str, str]]" = OrderedDict()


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


def _out_dir() -> Path:
    d = get_settings().tts_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cleanup_old_files(directory: Path) -> None:
    files = sorted(
        (p for p in directory.iterdir() if p.is_file() and p.suffix != ".part"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in files[KEEP_FILES:]:
        old.unlink(missing_ok=True)


def cached_file(audio_id: str, engine: str | None = None) -> Path | None:
    exts = [TTS_ENGINES[engine]["ext"]] if engine else [e["ext"] for e in TTS_ENGINES.values()]
    for ext in exts:
        path = _out_dir() / f"{audio_id}{ext}"
        if path.exists() and path.stat().st_size > 0:
            os.utime(path)  # tandai baru dipakai supaya tidak ikut dibersihkan
            return path
    return None


def prepare(text: str, engine: str, voice: str) -> tuple[str, Path | None]:
    """Return (audio_id, file_cache_atau_None). Kalau belum ada, job disimpan untuk di-stream."""
    clean = clean_text_for_tts(text)
    if not clean:
        raise TTSError("Tidak ada teks yang bisa dibacakan.")
    if engine not in TTS_ENGINES:
        raise TTSError(f"Engine TTS '{engine}' tidak dikenal.")

    audio_id = hashlib.sha256(f"{engine}|{voice}|{clean}".encode("utf-8")).hexdigest()[:32]
    cached = cached_file(audio_id, engine)
    if cached is None:
        _jobs[audio_id] = (clean, engine, voice)
        _jobs.move_to_end(audio_id)
        while len(_jobs) > MAX_PENDING_JOBS:
            _jobs.popitem(last=False)
    return audio_id, cached


def job_engine(audio_id: str) -> str | None:
    job = _jobs.get(audio_id)
    return job[1] if job else None


async def stream_audio(audio_id: str) -> AsyncIterator[bytes]:
    """Edge TTS: alirkan MP3 sambil menyimpan ke cache (file .part → final saat selesai)."""
    clean, engine, voice = _jobs[audio_id]
    from app.services.tts import edge

    out_dir = _out_dir()
    part = out_dir / f"{audio_id}.part"
    final = out_dir / f"{audio_id}{TTS_ENGINES[engine]['ext']}"
    completed = False
    try:
        with open(part, "wb") as f:
            async for data in edge.stream(clean, voice):
                f.write(data)
                yield data
        completed = part.stat().st_size > 0
    except Exception:
        logger.exception("Streaming TTS gagal")
        raise
    finally:
        # Terputus di tengah (user menekan Berhenti / error) → jangan simpan file setengah jadi
        if completed:
            os.replace(part, final)
            _jobs.pop(audio_id, None)
            _cleanup_old_files(out_dir)
        else:
            part.unlink(missing_ok=True)


async def render_file(audio_id: str) -> Path:
    """Engine tanpa streaming (Coqui): buat file utuh, lalu kirim."""
    clean, engine, voice = _jobs[audio_id]
    output = _out_dir() / f"{audio_id}{TTS_ENGINES[engine]['ext']}"
    try:
        if engine == "edge":
            from app.services.tts import edge
            await edge.synthesize(clean, voice, output)
        elif engine == "aivis":
            from app.services.tts import aivis, translate
            japanese = await run_in_threadpool(translate.to_japanese, clean)
            await run_in_threadpool(aivis.synthesize, japanese, voice, output)
        else:
            from app.services.tts import coqui
            await run_in_threadpool(coqui.synthesize, clean, voice, output)
    except TTSError:
        output.unlink(missing_ok=True)
        raise
    except ImportError as e:
        raise TTSError(f"Engine '{engine}' belum terpasang: {e.name or e}. Lihat README.") from e
    except Exception as e:
        logger.exception("TTS gagal")
        output.unlink(missing_ok=True)
        raise TTSError(f"TTS gagal: {e}") from e
    _jobs.pop(audio_id, None)
    _cleanup_old_files(_out_dir())
    return output


async def synthesize(text: str, engine: str, voice: str) -> str:
    """Buat file audio utuh (tanpa streaming). Return nama filenya di data/tts."""
    audio_id, cached = prepare(text, engine, voice)
    if cached:
        return cached.name
    return (await render_file(audio_id)).name
