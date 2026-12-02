from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import FileResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.schemas import TTSRequest, TTSResponse
from app.services import tts
from app.services.settings_store import get_tts_config
from app.services.tts import aivis
from app.services.tts.engines import DEFAULT_TTS

router = APIRouter(prefix="/tts", tags=["tts"])

AudioId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


def _stream_url(audio_id: str) -> str:
    return f"/api/tts/stream/{audio_id}"


@router.post("", response_model=TTSResponse)
async def text_to_speech(req: TTSRequest):
    """
    Siapkan audio untuk teks ini. URL (relatif terhadap backend) selalu
    /api/tts/stream/<id>: file cache kalau sudah ada, atau streaming kalau belum.

    parts=true dengan AivisSpeech: teks diterjemahkan sekarang lalu dipecah per kalimat;
    tiap kalimat dibuat berurutan di latar belakang, jadi kalimat pertama bisa langsung
    diputar sementara sisanya masih dibuat.
    """
    cfg = await run_in_threadpool(get_tts_config)
    if cfg["engine"] == "aivis" and not await run_in_threadpool(aivis.is_running):
        # AivisSpeech belum dibuka → tetap bersuara lewat Edge TTS (bahasa Indonesia)
        cfg = dict(DEFAULT_TTS)
    try:
        if req.parts and cfg["engine"] == "aivis":
            parts = await run_in_threadpool(tts.prepare_parts, req.text, cfg["voice"])
            urls = [_stream_url(audio_id) for audio_id, _ in parts]
            return {"audio_url": urls[0], "engine": "aivis", "audio_urls": urls, "weights": [w for _, w in parts]}
        audio_id, _cached = tts.prepare(req.text, cfg["engine"], cfg["voice"])
    except tts.TTSError as e:
        raise HTTPException(status_code=400, detail=str(e))
    url = _stream_url(audio_id)
    return {"audio_url": url, "engine": cfg["engine"], "audio_urls": [url] if req.parts else None,
            "weights": [1] if req.parts else None}


@router.get("/stream/{audio_id}")
async def stream(audio_id: AudioId):
    cached = tts.cached_file(audio_id)
    if cached:
        return FileResponse(cached, media_type="audio/mpeg" if cached.suffix == ".mp3" else "audio/wav")

    if tts.is_part(audio_id):  # kalimat yang sedang / akan dibuat di latar belakang
        try:
            path = await run_in_threadpool(tts.wait_part, audio_id)
        except tts.TTSError as e:
            raise HTTPException(status_code=500, detail=str(e))
        return FileResponse(path, media_type="audio/wav")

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
