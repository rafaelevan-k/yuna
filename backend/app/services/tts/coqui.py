"""
Engine Coqui YourTTS (opsional, offline, voice clone).

coqui-tts 0.27 tidak kompatibel dengan transformers versi baru, jadi ada
patch kompatibilitas di bawah. Patch hanya dijalankan saat engine ini pertama
kali dipakai, tidak memengaruhi bagian lain aplikasi.
"""
import logging
import os
import threading
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_model = None
_lock = threading.Lock()


def _patch_transformers() -> None:
    import torch
    import transformers
    import transformers.utils.import_utils as imp_utils
    from packaging import version
    from transformers.generation import utils as gen_utils

    if not hasattr(imp_utils, "is_torch_greater_or_equal"):
        imp_utils.is_torch_greater_or_equal = lambda v: version.parse(torch.__version__) >= version.parse(v)
    if not hasattr(transformers, "pytorch_utils"):
        class _PytorchUtils:
            isin_mps_friendly = staticmethod(lambda x, y: torch.isin(x, y))
        transformers.pytorch_utils = _PytorchUtils()

    gen_utils.GenerationMixin._validate_model_class = lambda *a, **k: None
    gen_utils.GenerationMixin._validate_model_kwargs = lambda *a, **k: None
    gen_utils.GenerationMixin._validate_generated_length = lambda *a, **k: None
    gen_utils.GenerationMixin.prepare_inputs_for_generation = lambda self, input_ids, **kw: {"input_ids": input_ids, **kw}
    gen_utils.GenerationMixin._update_model_kwargs_for_generation = lambda self, outputs, model_kwargs, **kw: model_kwargs

    def _prepare_config(self, generation_config=None, **kwargs):
        from transformers.generation.configuration_utils import GenerationConfig
        if generation_config is None:
            generation_config = getattr(self, "generation_config", None) or GenerationConfig()
        self.generation_config = generation_config
        drop = {"bos_token_id", "pad_token_id", "eos_token_id", "max_length"}
        return generation_config, {k: v for k, v in kwargs.items() if k not in drop}

    gen_utils.GenerationMixin._prepare_generation_config = _prepare_config


def _load_model():
    global _model
    with _lock:
        if _model is None:
            os.environ.setdefault("COQUI_TOS_AGREED", "1")
            try:
                _patch_transformers()
            except Exception as e:  # patch tidak wajib di versi lain
                logger.warning("Patch transformers untuk Coqui gagal: %s", e)
            from TTS.api import TTS

            logger.info("Memuat model Coqui YourTTS…")
            _model = TTS("tts_models/multilingual/multi-dataset/your_tts").to("cpu")
    return _model


def _clean_sample(source: Path) -> Path:
    """Normalisasi sample (mono, 22050 Hz) sekali saja, lalu di-cache."""
    target = source.with_name(f"{source.stem}.clean.wav")
    if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
        return target
    try:
        import torch
        import torchaudio

        waveform, sr = torchaudio.load(str(source))
        if waveform.shape[0] > 1:
            waveform = torch.mean(waveform, dim=0, keepdim=True)
        if sr != 22050:
            waveform = torchaudio.transforms.Resample(sr, 22050)(waveform)
        torchaudio.save(str(target), waveform, 22050)
        return target
    except Exception as e:
        logger.warning("Normalisasi sample gagal, pakai file asli: %s", e)
        return source


def synthesize(text: str, voice: str, output: Path) -> None:
    sample = get_settings().voices_dir / f"{voice}.wav"
    if not sample.exists():
        raise FileNotFoundError(f"Sample suara tidak ditemukan: {sample}")
    _load_model().tts_to_file(
        text=text,
        speaker_wav=str(_clean_sample(sample)),
        language="en",  # YourTTS hanya mendukung en / fr-fr / pt-br
        file_path=str(output),
    )
