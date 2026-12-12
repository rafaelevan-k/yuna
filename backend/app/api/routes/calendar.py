"""Google Calendar: OAuth client pengguna, login, setelan pengingat, acara, dan kabar acara yang segera mulai."""
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, Field

from app.services.gcal import api, assistant, oauth, store
from app.services.gcal.store import CalendarError

from app.services.telegram import notify

router = APIRouter(prefix="/calendar", tags=["calendar"])


class ClientBody(BaseModel):
    client_id: str = Field(..., max_length=200)
    client_secret: str | None = Field(None, max_length=200)


class SettingsBody(BaseModel):
    remind_minutes: int


class NewEvent(BaseModel):
    title: str = Field(..., min_length=1, max_length=api.TITLE_MAX)
    start: datetime
    end: datetime | None = None
    all_day: bool = False
    location: str = Field("", max_length=300)


def _bad(e: CalendarError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


@router.get("")
def read_status():
    return {**store.public(), "login": oauth.status()}


@router.put("/client")
def save_client(body: ClientBody):
    try:
        store.set_client(body.client_id, body.client_secret)
    except CalendarError as e:
        raise _bad(e)
    return read_status()


@router.post("/connect")
def connect():
    """Buka halaman login Google di browser. Status login bisa dipantau lewat GET /api/calendar."""
    try:
        return {"auth_url": oauth.start()}
    except CalendarError as e:
        raise _bad(e)


@router.post("/disconnect")
def disconnect():
    oauth.disconnect()
    return read_status()


@router.patch("/settings")
def update_settings(body: SettingsBody):
    try:
        store.set_remind_minutes(body.remind_minutes)
    except CalendarError as e:
        raise _bad(e)
    return read_status()


@router.get("/events")
def read_events(days: int = Query(7, ge=1, le=31)):
    now = datetime.now().astimezone()
    try:
        events = api.list_events(now - timedelta(hours=1), now + timedelta(days=days))
    except CalendarError as e:
        raise _bad(e)
    return {"events": [e.public() for e in events]}


@router.post("/events", status_code=201)
def add_event(body: NewEvent):
    try:
        return api.create_event(body.title, body.start, body.end, body.all_day, body.location).public()
    except CalendarError as e:
        raise _bad(e)


@router.delete("/events/{event_id}", status_code=204)
def remove_event(event_id: str = Path(..., pattern=r"^[A-Za-z0-9_]{1,1024}$")):
    try:
        api.delete_event(event_id)
    except CalendarError as e:
        raise _bad(e)


@router.post("/notices")
def notices():
    """Acara yang segera mulai, masing-masing sekali (diucapkan Yuna Desktop)."""
    try:
        events = assistant.due_notices()
    except CalendarError:
        return {"events": []}  # offline / token kedaluwarsa: dicoba lagi di putaran berikutnya
    notify.forward_events(events)
    return {"events": events}
