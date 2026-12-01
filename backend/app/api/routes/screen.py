from fastapi import APIRouter, HTTPException

from app.services import screen

router = APIRouter(prefix="/screen", tags=["screen"])


@router.post("")
def capture():
    """Screenshot layar utama, disimpan sebagai file upload. Dipakai tombol "lihat layar" di Yuna desktop."""
    try:
        return {"filename": screen.capture()}
    except screen.ScreenError as e:
        raise HTTPException(status_code=400, detail=str(e))
