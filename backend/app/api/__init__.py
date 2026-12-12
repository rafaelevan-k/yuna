from fastapi import APIRouter

from app.api.routes import avatars, briefing, calendar, chat, mail, profile, reminders, files, projects, screen, sessions, settings, stt, telegram, tts

api_router = APIRouter(prefix="/api")
api_router.include_router(chat.router)
api_router.include_router(sessions.router)
api_router.include_router(files.router)
api_router.include_router(settings.router)
api_router.include_router(tts.router)
api_router.include_router(projects.router)
api_router.include_router(stt.router)
api_router.include_router(screen.router)
api_router.include_router(avatars.router)
api_router.include_router(reminders.router)
api_router.include_router(profile.router)
api_router.include_router(briefing.router)
api_router.include_router(mail.router)
api_router.include_router(calendar.router)
api_router.include_router(telegram.router)


@api_router.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
