"""Project (folder kode) untuk mode coding: dipilih per sesi."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from starlette.concurrency import run_in_threadpool

from app.schemas import SESSION_ID, PickedFolder, ProjectInfo, ProjectList, ProjectPath, SessionProject
from app.services import folder_picker, projects

router = APIRouter(tags=["projects"])

SessionIdPath = Annotated[str, Path(max_length=100, pattern=SESSION_ID)]


@router.get("/projects", response_model=ProjectList)
def recent_projects(limit: Annotated[int, Query(ge=1, le=30)] = 8):
    """Project yang terakhir dipakai, terbaru di atas."""
    return {"projects": projects.recent(limit)}


@router.post("/projects/pick", response_model=PickedFolder)
async def pick_folder(body: ProjectPath | None = None):
    """Buka dialog pilih folder Windows di PC ini; menunggu sampai Revs memilih / membatalkan."""
    try:
        path = await run_in_threadpool(folder_picker.pick_folder, body.path if body else "")
    except folder_picker.PickerBusy as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Dialog pilih folder gagal dibuka: {e}")
    return {"path": path}


@router.post("/projects/reindex", response_model=ProjectInfo)
def reindex(body: ProjectPath):
    try:
        return projects.reindex(body.path)
    except projects.ProjectError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions/{session_id}/project", response_model=SessionProject)
def session_project(session_id: SessionIdPath):
    return {"project": projects.for_session(session_id)}


@router.put("/sessions/{session_id}/project", response_model=SessionProject)
def set_session_project(session_id: SessionIdPath, body: ProjectPath):
    """Pilih project untuk sesi ini; index dibuat di background kalau belum ada."""
    try:
        return {"project": projects.set_for_session(session_id, body.path)}
    except projects.ProjectError as e:
        raise HTTPException(status_code=400, detail=str(e))
