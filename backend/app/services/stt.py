"""
Speech-to-text lokal dengan faster-whisper (gratis, tanpa internet setelah model diunduh).

Model diunduh sekali ke data/models/whisper saat pertama dipakai, lalu disimpan di
memori. Jalan di GPU NVIDIA kalau library CUDA-nya ada, selain itu di CPU (int8).
"""
import logging
import tempfile
import threading
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 15 * 1024 * 1024  # ~ beberapa menit audio webm/opus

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
            )
            return " ".join(s.text.strip() for s in segments).strip()
        except Exception as e:
            raise STTError(f"Gagal mengenali suara: {e}")
