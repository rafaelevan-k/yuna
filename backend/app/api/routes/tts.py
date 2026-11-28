from fastapi import APIRouter, HTTPException

from app.schemas import TTSRequest, TTSResponse
from app.services import tts
from app.services.settings_store import get_tts_config

router = APIRouter(prefix="/tts", tags=["tts"])


@router.post("", response_model=TTSResponse)
async def text_to_speech(req: TTSRequest):
    cfg = get_tts_config()
    try:
        filename = await tts.synthesize(req.text, cfg["engine"], cfg["voice"])
    except tts.TTSError as e:
        raise HTTPException(status_code=500, detail=str(e))
    # URL relatif terhadap backend; frontend menambahkan API_BASE
    return {"audio_url": f"/media/tts/{filename}"}
