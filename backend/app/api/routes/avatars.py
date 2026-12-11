"""Model avatar kustom (VRM) untuk Yuna Desktop: upload sekali, pakai lagi kapan pun."""
from fastapi import APIRouter, File, Form, HTTPException, Path, UploadFile
from fastapi.responses import FileResponse

from app.services.avatars import ID_PATTERN, AvatarError, avatar_path, delete_avatar, list_avatars, save_avatar

router = APIRouter(prefix="/avatars", tags=["avatars"])
AvatarId = Path(..., pattern=ID_PATTERN)


@router.get("")
def read_avatars():
    return {"avatars": list_avatars()}


@router.post("", status_code=201)
async def upload_avatar(
    file: UploadFile = File(...),
    name: str = Form(..., max_length=200),
    kind: str = Form(..., max_length=10),
):
    """Hanya .vrm yang isinya benar-benar VRM; selain itu ditolak dan tidak disimpan."""
    try:
        return await save_avatar(file, name, kind)
    except AvatarError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@router.get("/{avatar_id}/file")
def avatar_file(avatar_id: str = AvatarId):
    path = avatar_path(avatar_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Model tidak ditemukan.")
    return FileResponse(path, media_type="model/gltf-binary", headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/{avatar_id}", status_code=204)
def remove_avatar(avatar_id: str = AvatarId):
    if not delete_avatar(avatar_id):
        raise HTTPException(status_code=404, detail="Model tidak ditemukan.")
