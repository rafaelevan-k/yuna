from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from app.schemas import RagIndexRequest, RagStatus
from app.services import rag

router = APIRouter(prefix="/rag", tags=["rag"])


def _status() -> RagStatus:
    meta = rag.index_status()
    return RagStatus(indexed=True, **meta) if meta else RagStatus(indexed=False)


@router.get("", response_model=RagStatus)
def status():
    """Project yang sedang di-index untuk mode coding."""
    return _status()


@router.post("/index", response_model=RagStatus)
async def index(req: RagIndexRequest):
    try:
        await run_in_threadpool(rag.index_project, req.path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _status()
