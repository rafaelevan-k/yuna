"""Email terjadwal: akun pengirim (Gmail + App Password), draf, persetujuan, dan kabar terkirim."""
from datetime import datetime

from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel, Field

from app.services.mail import inbox, reading, sender, store
from app.services.mail.store import MailError
from app.services.telegram import notify

router = APIRouter(prefix="/mail", tags=["mail"])
EmailId = Path(..., pattern=r"^[0-9a-f]{32}$")


class AccountPatch(BaseModel):
    address: str | None = Field(None, max_length=254)
    app_password: str | None = Field(None, max_length=100)
    from_name: str | None = Field(None, max_length=60)
    inbox_briefing: bool | None = None
    inbox_notify: bool | None = None


class NewEmail(BaseModel):
    to: list[str] = Field(..., min_length=1, max_length=store.MAX_RECIPIENTS)
    subject: str = Field(..., max_length=store.SUBJECT_MAX)
    body: str = Field(..., max_length=store.BODY_MAX)
    send_at: datetime
    approve: bool = False


class EmailPatch(BaseModel):
    to: list[str] | None = Field(None, min_length=1, max_length=store.MAX_RECIPIENTS)
    subject: str | None = Field(None, max_length=store.SUBJECT_MAX)
    body: str | None = Field(None, max_length=store.BODY_MAX)
    send_at: datetime | None = None


def _bad(e: MailError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))


@router.get("/account")
def read_account():
    return store.public_account()


@router.patch("/account")
def update_account(body: AccountPatch):
    try:
        return store.set_account(body.address, body.app_password, body.from_name, body.inbox_briefing, body.inbox_notify)
    except MailError as e:
        raise _bad(e)


@router.post("/account/test")
def test_account():
    """Kirim email uji ke alamat pengirim sendiri, untuk memastikan login SMTP-nya benar."""
    account = store.get_account()
    if not account["address"] or not account["app_password"]:
        raise HTTPException(status_code=400, detail="Isi alamat Gmail dan App Password dulu.")
    try:
        sender.send(
            account, [account["address"]], "Tes email dari Yuna",
            "Halo! Kalau email ini sampai, akun email Yuna sudah siap mengirim email terjadwal.",
        )
    except MailError as e:
        raise _bad(e)
    return {"sent_to": account["address"]}


@router.get("/inbox")
def read_inbox(days: int = Query(2, ge=1, le=30)):
    """Email utama yang belum dibaca (tanpa menandainya sudah dibaca)."""
    try:
        return {"emails": [m.public() for m in inbox.unread(days=days)]}
    except MailError as e:
        raise _bad(e)


@router.post("/inbox/notices")
def inbox_notices(session_id: str | None = Query(None, max_length=100, pattern=r"^[\w-]+$")):
    """
    Email penting yang baru masuk, masing-masing sekali (dikabarkan Yuna Desktop). Dengan session_id,
    "ringkas emailnya" / "balas emailnya" di sesi chat itu merujuk email yang baru dikabarkan.
    """
    try:
        found = inbox.new_important()
    except MailError:
        return {"emails": []}  # offline / App Password salah: dicoba lagi nanti
    if found and session_id:
        reading.remember_listing(session_id, [m.uid for m in found])
    emails = [m.public() for m in found]
    notify.forward_inbox(emails, [m.uid for m in found])
    return {"emails": emails}


@router.get("/emails")
def read_emails():
    return {"emails": store.list_emails(), "account_ready": store.account_ready()}


@router.post("/emails", status_code=201)
def create_email(body: NewEmail):
    try:
        return store.add_email(body.to, body.subject, body.body, body.send_at, status="scheduled" if body.approve else "draft")
    except MailError as e:
        raise _bad(e)


@router.patch("/emails/{email_id}")
def edit_email(body: EmailPatch, email_id: str = EmailId):
    try:
        return store.update_email(email_id, to=body.to, subject=body.subject, body=body.body, send_at=body.send_at)
    except KeyError:
        raise HTTPException(status_code=404, detail="Email tidak ditemukan.")
    except MailError as e:
        raise _bad(e)


@router.post("/emails/{email_id}/approve")
def approve_email(email_id: str = EmailId):
    try:
        return store.approve(email_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Email tidak ditemukan.")
    except MailError as e:
        raise _bad(e)


@router.post("/emails/{email_id}/unapprove")
def unapprove_email(email_id: str = EmailId):
    try:
        return store.unapprove(email_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Email tidak ditemukan.")


@router.delete("/emails/{email_id}", status_code=204)
def remove_email(email_id: str = EmailId):
    if not store.delete_email(email_id):
        raise HTTPException(status_code=404, detail="Email tidak ditemukan.")


@router.post("/notices")
def claim_notices():
    """Email yang baru terkirim / gagal / terlewat, masing-masing sekali (dikabarkan Yuna Desktop)."""
    items = store.claim_notices()
    notify.forward_mail(items)
    return {"emails": items}
