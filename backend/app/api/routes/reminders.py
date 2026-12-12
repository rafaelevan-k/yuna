"""Pengingat: dibuat lewat chat ("ingatkan aku ...") atau Pengaturan desktop, diucapkan Yuna Desktop."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from app.services.telegram import notify
from app.services.reminders import ReminderError, add_reminder, claim_due, delete_reminder, list_reminders

router = APIRouter(prefix="/reminders", tags=["reminders"])
ReminderId = Path(..., pattern=r"^[0-9a-f]{32}$")


class NewReminder(BaseModel):
    text: str = Field(..., min_length=1, max_length=200)
    due_at: datetime
    repeat_minutes: int | None = Field(None, ge=1, le=7 * 24 * 60)


@router.get("")
def read_reminders():
    return {"reminders": list_reminders()}


@router.post("", status_code=201)
def create_reminder(body: NewReminder):
    due = body.due_at if body.due_at.tzinfo else body.due_at.astimezone()
    if due <= datetime.now().astimezone():
        raise HTTPException(status_code=400, detail="Waktunya sudah lewat.")
    try:
        return add_reminder(body.text, due, body.repeat_minutes)
    except ReminderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/claim")
def due_reminders():
    """Pengingat yang sudah waktunya. Masing-masing hanya dikembalikan sekali (dipakai Yuna Desktop)."""
    items = claim_due()
    notify.forward_reminders(items)  # juga ke HP kalau kamu tidak di depan PC
    return {"reminders": items}


@router.delete("/{reminder_id}", status_code=204)
def remove_reminder(reminder_id: str = ReminderId):
    if delete_reminder(reminder_id) is None:
        raise HTTPException(status_code=404, detail="Pengingat tidak ditemukan.")
