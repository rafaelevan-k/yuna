"""
Entry point FastAPI.

    uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import api_router
from app.core.config import get_settings
from app.core.security import install_security
from app.services.mail import scheduler as mail_scheduler
from app.services.telegram import bot as telegram_bot

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_dirs()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        logging.getLogger("yuna").info("Data dir: %s", settings.data_dir)
        mail_scheduler.start()  # kirim email terjadwal saat waktunya
        telegram_bot.start()  # notifikasi ke HP dan chat dari HP (kalau token bot sudah diisi)
        yield
        telegram_bot.stop()
        mail_scheduler.stop()

    app = FastAPI(title="Yuna AI API", version="2.0.0", lifespan=lifespan)
    install_security(app, settings.origins)
    app.include_router(api_router)
    return app


app = create_app()
