"""Skema request/response API (Pydantic)."""
from typing import Literal

from pydantic import BaseModel, Field

PROVIDER_ID = r"^[a-z0-9_]{1,40}$"
SESSION_ID = r"^[A-Za-z0-9_\-]+$"


# ---------------------------------------------------------------- chat
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    mode: Literal["chat", "coding"] = "chat"
    session_id: str = Field("default", max_length=100, pattern=SESSION_ID)
    attachment: str | None = Field(None, max_length=200)  # nama file hasil upload untuk pesan ini


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    timestamp: str
    attachment: str | None = None


class HistoryResponse(BaseModel):
    messages: list[HistoryMessage]


class ContextUsage(BaseModel):
    used: int
    limit: int
    estimated: bool


class SessionInfo(BaseModel):
    id: str
    title: str
    title_source: Literal["auto", "smart", "manual"]
    updated_at: str
    message_count: int


class SessionList(BaseModel):
    sessions: list[SessionInfo]


class RenameSession(BaseModel):
    title: str = Field(..., min_length=1, max_length=60)


# ---------------------------------------------------------------- files
class UploadResponse(BaseModel):
    filename: str


class FileListResponse(BaseModel):
    files: list[str]


# ---------------------------------------------------------------- settings
class ModelSettings(BaseModel):
    provider: str | None = Field(None, pattern=PROVIDER_ID)
    model: str | None = Field(None, max_length=150, pattern=r"^[A-Za-z0-9._:\-/@]*$")


class ProviderSettings(BaseModel):
    api_key: str | None = Field(None, max_length=500)
    base_url: str | None = Field(None, max_length=300)
    context_tokens: int | None = Field(None, ge=0, le=2_000_000)


class TTSSettings(BaseModel):
    engine: str | None = Field(None, pattern=PROVIDER_ID)
    voice: str | None = Field(None, max_length=100)


class PersonaSettings(BaseModel):
    # "" = kembali ke persona bawaan
    chat: str | None = Field(None, max_length=8000)
    coding: str | None = Field(None, max_length=8000)


class SettingsPatch(BaseModel):
    model: ModelSettings | None = None
    providers: dict[str, ProviderSettings] = Field(default_factory=dict, max_length=20)
    clear_keys: list[str] = Field(default_factory=list, max_length=20)
    tts: TTSSettings | None = None
    auto_compact: bool | None = None
    persona: PersonaSettings | None = None


# ---------------------------------------------------------------- tts
class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)
    # true = boleh dipecah per kalimat (AivisSpeech), supaya suara mulai tanpa menunggu semuanya
    parts: bool = False


class TTSResponse(BaseModel):
    audio_url: str  # potongan pertama (atau satu-satunya)
    engine: str | None = None  # engine yang benar-benar dipakai (bisa fallback ke edge)
    audio_urls: list[str] | None = None  # semua potongan berurutan (kalau parts=true)
    weights: list[int] | None = None  # panjang teks tiap potongan, untuk memperkirakan durasi


# ---------------------------------------------------------------- project (mode coding)
class ProjectPath(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)


class ProjectInfo(BaseModel):
    root: str
    name: str
    state: Literal["ready", "indexing", "none", "missing", "error"]
    files: int = 0
    chunks: int = 0
    indexed_at: float | None = None
    error: str | None = None


class ProjectList(BaseModel):
    projects: list[ProjectInfo]


class SessionProject(BaseModel):
    project: ProjectInfo | None = None


class PickedFolder(BaseModel):
    path: str | None = None  # None = dibatalkan