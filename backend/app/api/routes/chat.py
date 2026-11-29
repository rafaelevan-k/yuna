from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.schemas import SESSION_ID, ChatRequest, ContextUsage, HistoryResponse
from app.services import memory
from app.services.chat.orchestrator import chat_stream, context_usage

router = APIRouter(prefix="/chat", tags=["chat"])

SessionId = Annotated[str, Query(max_length=100, pattern=SESSION_ID)]


@router.post("/stream")
def stream(req: ChatRequest) -> StreamingResponse:
    """Jawaban Yuna sebagai Server-Sent Events (data: … / event: end)."""
    return StreamingResponse(
        chat_stream(req.message, req.mode, req.session_id, attachment=req.attachment),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/history", response_model=HistoryResponse)
def history(session_id: SessionId, limit: Annotated[int, Query(ge=1, le=500)] = 200):
    """Riwayat percakapan satu sesi, untuk ditampilkan lagi setelah halaman di-refresh."""
    return {"messages": memory.list_messages(session_id, limit)}


@router.get("/context", response_model=ContextUsage)
def context(session_id: SessionId, mode: Annotated[Literal["chat", "coding"], Query()] = "chat"):
    """Token konteks yang terpakai sesi ini dibanding batas konteks model."""
    return context_usage(session_id, mode)


@router.delete("/history", status_code=204)
def clear_history(session_id: SessionId) -> None:
    memory.clear_session(session_id)
