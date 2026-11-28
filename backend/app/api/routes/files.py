from fastapi import APIRouter, File, HTTPException, UploadFile

from app.schemas import FileListResponse, UploadResponse
from app.services.files import UploadError, list_uploaded_files, save_upload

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
