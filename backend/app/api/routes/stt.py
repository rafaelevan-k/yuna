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
def warmup():
    """Muat model di latar belakang supaya rekaman pertama tidak menunggu lama."""
    if stt.available():
        threading.Thread(target=_safe_load, daemon=True).start()
    return {"available": stt.available()}


def _safe_load():
    try:
        stt._load()
    except stt.STTError:
        pass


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
