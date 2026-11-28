from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query

from app.schemas import SESSION_ID, RenameSession, SessionInfo, SessionList
from app.services import memory

router = APIRouter(prefix="/sessions", tags=["sessions"])

SessionIdPath = Annotated[str, Path(max_length=100, pattern=SESSION_ID)]


@router.get("", response_model=SessionList)
def list_sessions(
    mode: Annotated[Literal["chat", "coding"], Query()] = "chat",
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    """Riwayat sesi per mode, terbaru di atas."""
    return {"sessions": memory.list_sessions(mode, limit)}


@router.patch("/{session_id}", response_model=SessionInfo)
def rename_session(session_id: SessionIdPath, body: RenameSession):
    if not memory.set_title(session_id, body.title, "manual"):
        raise HTTPException(status_code=404, detail="Sesi tidak ditemukan.")
    session = memory.get_session(session_id)
    match = next((s for s in memory.list_sessions(session["mode"], 500) if s["id"] == session_id), None)
    return match or {**session, "message_count": 0}


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: SessionIdPath) -> None:
    memory.delete_session(session_id)
