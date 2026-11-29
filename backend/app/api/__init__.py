from fastapi import APIRouter

from app.api.routes import chat, files, projects, sessions, settings, tts

api_router = APIRouter(prefix="/api")
api_router.include_router(chat.router)
api_router.include_router(sessions.router)
api_router.include_router(files.router)
api_router.include_router(settings.router)
api_router.include_router(tts.router)
api_router.include_router(projects.router)


@api_router.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
