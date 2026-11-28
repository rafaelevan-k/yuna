from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.schemas import ChatRequest
from app.services.chat.orchestrator import chat_stream

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/stream")
def stream(req: ChatRequest) -> StreamingResponse:
    """Jawaban Yuna sebagai Server-Sent Events (data: … / event: end)."""
    return StreamingResponse(
        chat_stream(req.message, req.mode, req.session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
