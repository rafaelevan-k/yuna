"""Nama panggilan pengguna dan memori jangka panjang Yuna tentang dia."""
from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from app.services import profile

router = APIRouter(prefix="/profile", tags=["profile"])
FactId = Path(..., pattern=r"^[0-9a-f]{32}$")


class ProfilePatch(BaseModel):
    name: str | None = Field(None, max_length=100)
    auto_learn: bool | None = None
    city: str | None = Field(None, max_length=200)
    news_topic: str | None = Field(None, max_length=200)


class FactBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)


def _error(e: profile.ProfileError):
    return HTTPException(status_code=400, detail=str(e))


@router.get("")
def read_profile():
    """{name, facts, auto_learn, city, news_topic}. name "" = belum diisi (tampilkan perkenalan)."""
    return profile.public_profile()


@router.patch("")
def update_profile(patch: ProfilePatch):
    try:
        if patch.name is not None:
            profile.set_name(patch.name)
        if patch.auto_learn is not None:
            profile.set_auto_learn(patch.auto_learn)
        if patch.city is not None or patch.news_topic is not None:
            profile.set_briefing(patch.city, patch.news_topic)
    except profile.ProfileError as e:
        raise _error(e)
    return profile.public_profile()


@router.post("/facts", status_code=201)
def add_fact(body: FactBody):
    try:
        fact = profile.add_fact(body.text, source="manual")
    except profile.ProfileError as e:
        raise _error(e)
    if fact is None:
        raise HTTPException(status_code=409, detail="Yuna sudah mengingat itu.")
    return fact


@router.put("/facts/{fact_id}")
def edit_fact(body: FactBody, fact_id: str = FactId):
    try:
        fact = profile.update_fact(fact_id, body.text)
    except profile.ProfileError as e:
        raise _error(e)
    if fact is None:
        raise HTTPException(status_code=404, detail="Ingatan tidak ditemukan.")
    return fact


@router.delete("/facts/{fact_id}", status_code=204)
def remove_fact(fact_id: str = FactId):
    if not profile.delete_fact(fact_id):
        raise HTTPException(status_code=404, detail="Ingatan tidak ditemukan.")
