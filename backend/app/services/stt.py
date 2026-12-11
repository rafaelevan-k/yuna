"""
Speech-to-text lokal dengan faster-whisper (gratis, tanpa internet setelah model diunduh).

Model (default large-v3-turbo) diunduh sekali ke data/models/whisper saat pertama dipakai, lalu disimpan di
memori. Jalan di GPU NVIDIA kalau library CUDA-nya ada, selain itu di CPU (int8).
"""
import logging
import os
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


class STTError(Exception):
    pass


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def _load():
    """Model Whisper (dimuat sekali). GPU dicoba dulu, lalu CPU."""
    global _model
    with _model_lock:
        if _model is not None:
            return _model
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
                model = WhisperModel(settings.stt_model, device=device, compute_type=compute, download_root=str(root))
                if device == "cuda":
                    _probe(model)  # library CUDA yang kurang baru ketahuan saat dipakai
                logger.info("Whisper '%s' siap di %s", settings.stt_model, device)
                _model = model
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
