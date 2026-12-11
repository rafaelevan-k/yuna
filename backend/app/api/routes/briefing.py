"""Briefing pagi: diucapkan Yuna Desktop saat PC pertama kali dipakai pagi hari, atau diminta lewat chat."""
from fastapi import APIRouter

from app.services import briefing

router = APIRouter(prefix="/briefing", tags=["briefing"])


@router.get("")
def read_briefing():
    """{text, weather, schedule, news}. Butuh internet untuk cuaca & berita (dilewati kalau gagal)."""
    return briefing.build()
