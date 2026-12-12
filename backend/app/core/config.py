"""
Konfigurasi terpusat Yuna.

Semua path dihitung dari lokasi folder backend (bukan dari cwd), jadi server
bisa dijalankan dari folder mana pun. Nilai bisa di-override lewat env var
berawalan YUNA_ atau file backend/.env (lihat .env.example).
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5174, 5175, 4173, 1420)  # 1420 = Yuna desktop (Tauri) saat dev
] + [
    "http://tauri.localhost",  # Yuna desktop (Tauri) hasil build di Windows
    "tauri://localhost",  # Yuna desktop di macOS / Linux
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="YUNA_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = BACKEND_DIR / "data"
    voices_dir: Path = BACKEND_DIR / "assets" / "voices"
    # AivisSpeech Engine (TTS bahasa Jepang, jalan lokal). Port default aplikasinya 10101.
    aivis_url: str = "http://127.0.0.1:10101"
    # Speech-to-text lokal (faster-whisper): model tiny/base/small/medium/large-v3/large-v3-turbo, bahasa ("" = deteksi otomatis)
    stt_model: str = "large-v3-turbo"
    stt_language: str = "id"
    # Model kecil yang terus mendengarkan "Yuna" (wake word di Yuna Desktop). Cepat di CPU.
    stt_wake_model: str = "base"
    # Email terjadwal: backend mengirim email yang sudah disetujui saat waktunya tiba
    mail_scheduler: bool = True
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    # Bot Telegram: notifikasi ke HP dan chat dari HP (butuh token bot di Pengaturan)
    telegram_bot: bool = True

    # Origin tambahan (mis. domain Vercel), dipisah koma
    allowed_origins: str = ""

    max_upload_mb: int = 20
    max_avatar_mb: int = 200  # model VRM untuk Yuna Desktop (tekstur bisa besar)
    history_limit: int = 50  # maksimal pesan riwayat yang diambil dari DB
    # Batas token riwayat per request (pengendali biaya). Tetap dibatasi juga oleh
    # batas konteks model; mana yang lebih kecil yang dipakai.
    history_token_budget: int = 60_000
    # Auto compact: ringkas riwayat lama kalau yang belum diringkas melebihi ini
    compact_trigger_tokens: int = 24_000
    request_timeout_s: int = 300

    # ---- turunan ----
    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def avatars_dir(self) -> Path:
        return self.data_dir / "avatars"

    @property
    def tts_dir(self) -> Path:
        return self.data_dir / "tts"

    @property
    def rag_dir(self) -> Path:
        return self.data_dir / "rag"

    @property
    def session_db_path(self) -> Path:
        return self.data_dir / "session_memory.db"

    @property
    def profile_path(self) -> Path:
        return self.data_dir / "profile.json"

    @property
    def reminders_path(self) -> Path:
        return self.data_dir / "reminders.json"

    @property
    def mail_path(self) -> Path:
        return self.data_dir / "mail.json"

    @property
    def calendar_path(self) -> Path:
        return self.data_dir / "calendar.json"

    @property
    def telegram_path(self) -> Path:
        return self.data_dir / "telegram.json"

    @property
    def settings_path(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def origins(self) -> set[str]:
        extra = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        return set(DEFAULT_ORIGINS + extra)

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.uploads_dir, self.avatars_dir, self.tts_dir, self.rag_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
