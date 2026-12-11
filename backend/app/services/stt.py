"""
Speech-to-text lokal dengan faster-whisper (gratis, tanpa internet setelah model diunduh).

Model (default large-v3-turbo) diunduh sekali ke data/models/whisper saat pertama dipakai, lalu disimpan di
memori. Jalan di GPU NVIDIA kalau library CUDA-nya ada, selain itu di CPU (int8).
"""
import logging
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

from app.core.config import get_settings
from app.services.profile import who

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 15 * 1024 * 1024  # ~ beberapa menit audio webm/opus

# Kata yang sering dipakai: diberikan ke Whisper sebagai contoh konteks supaya
# nama dan perintah ini lebih sering dikenali dengan ejaan yang benar. Judul lagu berbahasa
# Inggris sengaja ikut dicontohkan supaya judul asing tetap ditulis dalam bahasa Inggris
# ("Risk It All", bukan "Rizkytol"), walaupun bahasa utamanya Indonesia.
VOCABULARY_PROMPT = (
    "Yuna, tolong bukain notepad dong. {nama} lagi ngoding pakai VS Code. "
    "Yuna, lihat layarku, ini error apa? Buka folder Downloads. "
    "Putar lagu Shape of You di Spotify. Setel lagu Die With A Smile by Bruno Mars. "
    "Puterin lagu Hati-Hati di Jalan di YouTube. Play Blinding Lights di Apple Music. "
    "Oke {nama}, aku dengerin kok."
)


def vocabulary_prompt() -> str:
    """Contoh kalimat untuk Whisper, dengan nama panggilan pengguna supaya ejaannya dikenali."""
    return VOCABULARY_PROMPT.replace("{nama}", who())


def _add_cuda_dll_dirs() -> None:
    """Windows: DLL CUDA dari paket pip nvidia-* (cuBLAS, cuDNN) supaya bisa dipakai ctranslate2."""
    if sys.platform != "win32":
        return
    base = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for sub in ("cublas", "cudnn", "cuda_nvrtc"):
        bin_dir = base / sub / "bin"
        if bin_dir.is_dir():
            os.add_dll_directory(str(bin_dir))
            if str(bin_dir) not in os.environ.get("PATH", ""):
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")

_model = None
_model_lock = threading.Lock()
_wake_model = None


class STTError(Exception):
    pass


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def _load():
    """Model Whisper utama (dimuat sekali). GPU dicoba dulu, lalu CPU."""
    global _model
    with _model_lock:
        if _model is None:
            _model = _create(get_settings().stt_model)
        return _model


def _load_wake():
    """Model kecil untuk wake word. Kalau sama dengan model utama, model utama yang dipakai."""
    global _wake_model
    name = get_settings().stt_wake_model
    if not name or name == get_settings().stt_model:
        return _load()
    with _model_lock:
        if _wake_model is None:
            _wake_model = _create(name)
        return _wake_model


def _create(name: str):
    """Muat satu model Whisper. Dipanggil sambil memegang _model_lock."""
    if not available():
        raise STTError("Paket faster-whisper belum terpasang. Jalankan: pip install -r requirements.txt")
    _add_cuda_dll_dirs()
    from faster_whisper import WhisperModel

    settings = get_settings()
    root = settings.data_dir / "models" / "whisper"
    root.mkdir(parents=True, exist_ok=True)
    last_error = None
    for device, compute in (("cuda", "float16"), ("cpu", "int8")):
        try:
            model = WhisperModel(name, device=device, compute_type=compute, download_root=str(root))
            if device == "cuda":
                _probe(model)  # library CUDA yang kurang baru ketahuan saat dipakai
            logger.info("Whisper '%s' siap di %s", name, device)
            return model
        except Exception as e:  # CUDA tidak ada / model gagal diunduh
            last_error = e
            logger.info("Whisper di %s tidak bisa dipakai: %s", device, e)
    raise STTError(f"Model Whisper gagal dimuat: {last_error}")


def _probe(model) -> None:
    import numpy as np

    list(model.transcribe(np.zeros(16000, dtype=np.float32), language="en")[0])


def transcribe(audio: bytes, suffix: str = ".webm") -> str:
    """Audio rekaman (webm/ogg/wav/mp3) → teks."""
    if not audio:
        raise STTError("Rekamannya kosong.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise STTError("Rekamannya terlalu panjang.")
    model = _load()
    language = get_settings().stt_language or None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"rekaman{suffix}"
        path.write_bytes(audio)
        try:
            segments, _info = model.transcribe(
                str(path),
                language=language,
                beam_size=5,
                vad_filter=True,  # buang jeda hening di awal/akhir
                condition_on_previous_text=False,
                initial_prompt=vocabulary_prompt(),
            )
            return " ".join(s.text.strip() for s in segments).strip()
        except Exception as e:
            raise STTError(f"Gagal mengenali suara: {e}")


# ------------------------------------------------------------------ wake word "Yuna"
MAX_WAKE_BYTES = 1024 * 1024  # potongan ucapan pendek (WAV 16 kHz, ~30 detik)
WAKE_PROMPT = "Yuna. Hai Yuna. Yuna, tolong."
# Ejaan yang sering keluar dari Whisper untuk "Yuna" (diucapkan cepat / logat berbeda)
_WAKE = re.compile(r"\b(?:y+u+n+a+h?|j+u+n+a+|yu+\s+na|you\s*na|yoona)\b", re.IGNORECASE)
_LEAD = re.compile(r"^(?:\W*\b(?:hai|hei|hey|halo|hallo|oke|ok|eh|hmm|nah|ya|yah|woi|oi)\b)*\W*", re.IGNORECASE)
WAKE_WINDOW = 4  # "Yuna" harus ada di kata-kata awal, bukan disebut di tengah obrolan


def _segments_text(model, path: Path, **options) -> str:
    segments, _info = model.transcribe(str(path), condition_on_previous_text=False, vad_filter=True, **options)
    return " ".join(s.text.strip() for s in segments).strip()


def split_wake(text: str) -> tuple[bool, str]:
    """("hai yuna, buka notepad") → (True, "buka notepad"). Yuna harus disebut di awal."""
    lead = _LEAD.match(text)
    rest = text[lead.end():] if lead else text
    m = _WAKE.search(rest)
    if not m or len(rest[:m.start()].split()) >= WAKE_WINDOW:
        return False, ""
    command = rest[m.end():].lstrip(" ,.!?…-–—").strip()
    return True, command


def detect_wake(audio: bytes, suffix: str = ".wav") -> dict:
    """
    Potongan ucapan → {"wake": bool, "command": str}. Model kecil memeriksa apakah "Yuna"
    dipanggil; kalau setelahnya ada perintah ("Yuna, buka notepad"), perintah itu ditulis
    ulang dengan model utama supaya lebih akurat.
    """
    if not audio:
        raise STTError("Rekamannya kosong.")
    if len(audio) > MAX_WAKE_BYTES:
        raise STTError("Potongan suaranya terlalu panjang.")
    language = get_settings().stt_language or None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"wake{suffix}"
        path.write_bytes(audio)
        try:
            quick = _segments_text(_load_wake(), path, language=language, beam_size=1, initial_prompt=WAKE_PROMPT)
            wake, command = split_wake(quick)
            if not wake:
                return {"wake": False, "command": ""}
            if len(command.split()) >= 2:
                full = _segments_text(_load(), path, language=language, beam_size=5, initial_prompt=vocabulary_prompt())
                full_wake, full_command = split_wake(full)
                command = full_command if full_wake else full or command
            return {"wake": True, "command": command}
        except STTError:
            raise
        except Exception as e:
            raise STTError(f"Gagal mengenali suara: {e}")
