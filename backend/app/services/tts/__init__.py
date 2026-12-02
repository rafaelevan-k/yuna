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
import threading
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
        (p for p in directory.iterdir() if p.is_file() and p.suffix != ".part" and p.stem not in _protected),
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


# ------------------------------------------------------------------ AivisSpeech per kalimat
# AivisSpeech butuh waktu kira-kira sepanjang suaranya. Kalau seluruh jawaban dibuat sekaligus,
# suara baru keluar setelah semuanya selesai (bisa 30+ detik). Jadi jawaban dipecah per
# kalimat dan dibuat berurutan di thread latar belakang; kalimat pertama siap dalam beberapa
# detik dan bisa diputar sambil kalimat berikutnya dibuat.

PART_WAIT_S = 180  # batas tunggu satu kalimat selesai dibuat
MAX_TRANSLATIONS = 50


class _Part:
    __slots__ = ("done", "error", "path")

    def __init__(self, path: Path):
        self.done = threading.Event()
        self.error: str | None = None
        self.path = path


_parts: dict[str, _Part] = {}  # id → kalimat yang belum selesai dibuat
_protected: set[str] = set()  # kalimat jawaban terakhir: jangan ikut dibersihkan
_translations: "OrderedDict[str, str]" = OrderedDict()  # teks Indonesia → Jepang
_lock = threading.Lock()
_generation = 0  # naik setiap jawaban baru; worker jawaban lama berhenti


def split_sentences(text: str, min_chars: int = 12, max_chars: int = 140) -> list[str]:
    """Pecah teks Jepang per kalimat. Kalimat sangat pendek digabung, yang sangat panjang dipotong di 、."""
    pieces = [p.strip() for p in re.findall(r"[^。！？!?…\n]+[。！？!?…]*[」』）)]*|[。！？!?…]+", text)]
    sentences: list[str] = []
    for piece in filter(None, pieces):
        while len(piece) > max_chars:
            cut = piece.rfind("、", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 3 else max_chars
            sentences.append(piece[:cut])
            piece = piece[cut:]
        if piece:
            sentences.append(piece)
    chunks: list[str] = []
    current = ""
    for s in sentences:
        current += s
        if len(current) >= min_chars:
            chunks.append(current)
            current = ""
    if current:
        if chunks:
            chunks[-1] += current
        else:
            chunks.append(current)
    return chunks


def _to_japanese(clean: str) -> str:
    from app.services.tts import translate

    with _lock:
        if clean in _translations:
            _translations.move_to_end(clean)
            return _translations[clean]
    try:
        japanese = translate.to_japanese(clean)
    except Exception as e:
        logger.exception("Terjemahan untuk suara gagal")
        raise TTSError(f"Terjemahan untuk suara gagal: {e}") from e
    if not japanese.strip():
        raise TTSError("Terjemahan untuk suara kosong.")
    with _lock:
        _translations[clean] = japanese
        while len(_translations) > MAX_TRANSLATIONS:
            _translations.popitem(last=False)
    return japanese


def prepare_parts(text: str, voice: str) -> list[tuple[str, int]]:
    """
    AivisSpeech per kalimat: terjemahkan, pecah, dan mulai buat audionya di latar belakang.
    Return [(audio_id, panjang_teks), ...] sesuai urutan bicara.
    """
    global _generation
    clean = clean_text_for_tts(text)
    if not clean:
        raise TTSError("Tidak ada teks yang bisa dibacakan.")
    chunks = split_sentences(_to_japanese(clean))
    out_dir = _out_dir()
    items: list[tuple[str, int]] = []
    todo: list[tuple[str, str, _Part]] = []
    with _lock:
        _generation += 1
        generation = _generation
        _protected.clear()
        for done in [k for k, p in _parts.items() if p.done.is_set()]:  # sisa jawaban lama
            del _parts[done]
        for chunk in chunks:
            audio_id = hashlib.sha256(f"aivis|{voice}|ja|{chunk}".encode("utf-8")).hexdigest()[:32]
            items.append((audio_id, len(chunk)))
            _protected.add(audio_id)
            if cached_file(audio_id, "aivis") is None:
                part = _Part(out_dir / f"{audio_id}.wav")
                _parts[audio_id] = part
                todo.append((audio_id, chunk, part))
    if todo:
        threading.Thread(target=_render_parts, args=(todo, voice, generation), daemon=True).start()
    return items


def _render_parts(todo: list[tuple[str, str, _Part]], voice: str, generation: int) -> None:
    from app.services.tts import aivis

    for i, (audio_id, chunk, part) in enumerate(todo):
        if generation != _generation:  # sudah ada jawaban baru: jangan buang waktu GPU
            for _, _, rest in todo[i:]:
                rest.error = "Dibatalkan karena ada jawaban baru."
                rest.done.set()
            break
        tmp = part.path.with_suffix(".wav.part")
        try:
            aivis.synthesize(chunk, voice, tmp)
            os.replace(tmp, part.path)
        except Exception as e:
            logger.exception("AivisSpeech gagal membuat kalimat")
            tmp.unlink(missing_ok=True)
            part.error = str(e) or "AivisSpeech gagal."
        finally:
            part.done.set()
    _cleanup_old_files(_out_dir())


def is_part(audio_id: str) -> bool:
    return audio_id in _parts


def wait_part(audio_id: str) -> Path:
    """Tunggu kalimat ini selesai dibuat (dipanggil dari thread pool)."""
    part = _parts.get(audio_id)
    if part is None:
        cached = cached_file(audio_id, "aivis")
        if cached:
            return cached
        raise TTSError("Audio tidak ditemukan.")
    if not part.done.wait(PART_WAIT_S):
        raise TTSError("AivisSpeech terlalu lama membuat suara.")
    with _lock:
        if _parts.get(audio_id) is part:
            del _parts[audio_id]
    if part.error:
        raise TTSError(part.error)
    return part.path


async def synthesize(text: str, engine: str, voice: str) -> str:
    """Buat file audio utuh (tanpa streaming). Return nama filenya di data/tts."""
    audio_id, cached = prepare(text, engine, voice)
    if cached:
        return cached.name
    return (await render_file(audio_id)).name
