from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.schemas import FileListResponse, UploadResponse
from app.services.files import IMAGE_TYPES, UploadError, list_uploaded_files, save_upload, uploaded_path

router = APIRouter(prefix="/files", tags=["files"])


@router.get("", response_model=FileListResponse)
def list_files():
    return {"files": list_uploaded_files()}


@router.post("", response_model=UploadResponse)
async def upload(file: UploadFile = File(...)):
    try:
        return {"filename": await save_upload(file)}
    except UploadError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@router.get("/{filename}/preview")
def preview(filename: str):
    """Gambar yang diupload, untuk thumbnail lampiran di chat. File selain gambar tidak dilayani."""
    path = uploaded_path(filename)
    media_type = IMAGE_TYPES.get(path.suffix.lower()) if path else None
    if media_type is None:
        raise HTTPException(status_code=404, detail="Gambar tidak ditemukan.")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})
