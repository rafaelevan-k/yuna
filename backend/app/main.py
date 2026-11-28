"""
Entry point FastAPI.

    uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import api_router
from app.core.config import get_settings
from app.core.security import install_security

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_dirs()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        logging.getLogger("yuna").info("Data dir: %s", settings.data_dir)
        yield

    app = FastAPI(title="Yuna AI API", version="2.0.0", lifespan=lifespan)
    install_security(app, settings.origins)
    app.include_router(api_router)
    app.mount("/media/tts", StaticFiles(directory=settings.tts_dir), name="tts-audio")
    return app


app = create_app()
