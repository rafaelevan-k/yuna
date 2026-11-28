from fastapi import APIRouter, HTTPException

from app.schemas import SettingsPatch
from app.services.settings_store import SettingsError, public_settings, update_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def read_settings():
    """Pengaturan provider/model/TTS. API key hanya tersamar."""
    return public_settings()


@router.post("")
def write_settings(patch: SettingsPatch):
    try:
        return update_settings(patch.model_dump(exclude_none=True))
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))
