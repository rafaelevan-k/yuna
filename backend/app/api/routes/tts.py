from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import FileResponse, StreamingResponse

from app.schemas import TTSRequest, TTSResponse
from app.services import tts
from app.services.settings_store import get_tts_config
from app.services.tts import aivis
from app.services.tts.engines import DEFAULT_TTS

router = APIRouter(prefix="/tts", tags=["tts"])

AudioId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


@router.post("", response_model=TTSResponse)
def text_to_speech(req: TTSRequest):
    """
    Siapkan audio untuk teks ini. URL (relatif terhadap backend) selalu
    /api/tts/stream/<id>: file cache kalau sudah ada, atau streaming kalau belum.
    """
    cfg = get_tts_config()
    if cfg["engine"] == "aivis" and not aivis.is_running():
        # AivisSpeech belum dibuka → tetap bersuara lewat Edge TTS (bahasa Indonesia)
        cfg = dict(DEFAULT_TTS)
    try:
        audio_id, _cached = tts.prepare(req.text, cfg["engine"], cfg["voice"])
    except tts.TTSError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"audio_url": f"/api/tts/stream/{audio_id}", "engine": cfg["engine"]}


@router.get("/stream/{audio_id}")
async def stream(audio_id: AudioId):
    cached = tts.cached_file(audio_id)
    if cached:
        return FileResponse(cached, media_type="audio/mpeg" if cached.suffix == ".mp3" else "audio/wav")

    engine = tts.job_engine(audio_id)
    if engine is None:
        raise HTTPException(status_code=404, detail="Audio tidak ditemukan. Minta ulang lewat POST /api/tts.")

    if engine == "edge":
        return StreamingResponse(
            tts.stream_audio(audio_id),
            media_type="audio/mpeg",
            headers={"Cache-Control": "no-store"},
        )
    try:
        path = await tts.render_file(audio_id)
    except tts.TTSError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return FileResponse(path, media_type="audio/wav")
