import threading
from pathlib import PurePath

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.services import stt

router = APIRouter(prefix="/stt", tags=["stt"])

AUDIO_SUFFIXES = {".webm", ".ogg", ".wav", ".mp3", ".m4a"}


@router.get("")
def status():
    return {"available": stt.available()}


@router.post("/warmup", status_code=202)
def warmup(wake: bool = False):
    """Muat model di latar belakang supaya rekaman pertama tidak menunggu lama. wake = juga model wake word."""
    if stt.available():
        threading.Thread(target=_safe_load, args=(wake,), daemon=True).start()
    return {"available": stt.available()}


def _safe_load(wake: bool = False):
    try:
        stt._load()
        if wake:
            stt._load_wake()
    except stt.STTError:
        pass


@router.post("/wake")
def wake(audio: UploadFile = File(...)):
    """Apakah potongan ucapan ini memanggil Yuna (dan perintah setelahnya, kalau ada)."""
    suffix = PurePath(audio.filename or "").suffix.lower()
    if suffix not in AUDIO_SUFFIXES:
        suffix = ".wav"
    data = audio.file.read(stt.MAX_WAKE_BYTES + 1)
    try:
        return stt.detect_wake(data, suffix)
    except stt.STTError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("")
def transcribe(audio: UploadFile = File(...)):
    suffix = PurePath(audio.filename or "").suffix.lower()
    if suffix not in AUDIO_SUFFIXES:
        suffix = ".webm"
    data = audio.file.read(stt.MAX_AUDIO_BYTES + 1)
    try:
        return {"text": stt.transcribe(data, suffix)}
    except stt.STTError as e:
        raise HTTPException(status_code=400, detail=str(e))
