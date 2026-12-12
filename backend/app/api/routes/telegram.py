"""Bot Telegram: token, pemasangan HP, kapan notifikasi ke HP, dan kehadiran Yuna Desktop."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.telegram import bot, notify, store
from app.services.telegram.store import TelegramError

router = APIRouter(prefix="/telegram", tags=["telegram"])


class TokenBody(BaseModel):
    token: str = Field(..., max_length=100)


class ModeBody(BaseModel):
    mode: str = Field(..., max_length=10)


class PresenceBody(BaseModel):
    idle_secs: int = Field(0, ge=0, le=10**7)


@router.get("")
def status():
    return store.public()


@router.put("/token")
def set_token(body: TokenBody):
    """Simpan token bot dari @BotFather setelah dicek ke Telegram. Token baru = HP perlu dipasangkan ulang."""
    try:
        token = store.check_token(body.token)
        username = bot.bot_username(token)
    except TelegramError as e:
        raise HTTPException(status_code=400, detail=str(e))
    old = store.get()
    same = old["token"] == token
    store.update(token=token, bot_username=username,
                 **({} if same else {"chat_id": None, "chat_name": "", "offset": 0}))
    store.clear_pairing()
    return store.public()


@router.post("/pair")
def pair():
    """Link sekali pakai (10 menit) untuk dibuka di HP: t.me/<bot>?start=<kode>."""
    data = store.get()
    if not (data["token"] and data["bot_username"]):
        raise HTTPException(status_code=400, detail="Simpan token bot dulu.")
    code = store.new_pairing_code()
    return {"link": f"https://t.me/{data['bot_username']}?start={code}", "expires_in": store.PAIR_S}


@router.patch("/mode")
def set_mode(body: ModeBody):
    try:
        store.set_mode(body.mode)
    except TelegramError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return store.public()


@router.post("/test")
def test_message():
    if not store.paired():
        raise HTTPException(status_code=400, detail="HP belum dipasangkan.")
    if not bot.send("👋 Ini pesan uji dari Yuna. Notifikasi ke HP sudah berfungsi!"):
        raise HTTPException(status_code=502, detail="Pesan gagal dikirim. Cek koneksi internet atau token bot.")
    return {"ok": True}


@router.delete("/pairing")
def unpair():
    """Lepaskan HP (token bot tetap)."""
    store.update(chat_id=None, chat_name="")
    store.clear_pairing()
    return store.public()


@router.delete("")
def disconnect():
    """Hapus token dan HP: bot berhenti dipakai Yuna."""
    store.update(token="", bot_username="", chat_id=None, chat_name="", offset=0)
    store.clear_pairing()
    return store.public()


@router.post("/presence")
def presence(body: PresenceBody):
    """Yuna Desktop menyala; idle_secs = berapa lama PC tidak disentuh. Dipakai mode "saat tidak di depan PC"."""
    notify.heartbeat(body.idle_secs)
    return {"away": notify.user_away()}
