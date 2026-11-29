"""
Engine AivisSpeech (TTS bahasa Jepang, gratis, jalan lokal di komputer).

AivisSpeech Engine memakai API yang kompatibel dengan VOICEVOX:
    GET  /speakers                      → daftar karakter + gaya suaranya (style id)
    POST /audio_query?text=&speaker=    → parameter pengucapan
    POST /synthesis?speaker=            → audio WAV
Aplikasi AivisSpeech harus sedang berjalan (default di port 10101).
"""
import httpx

from app.core.config import get_settings
from app.services.tts.romaji import voice_label


class AivisError(RuntimeError):
    pass


def _url(path: str) -> str:
    return get_settings().aivis_url.rstrip("/") + path


def list_voices(timeout: float = 3.0) -> list[tuple[str, str]] | None:
    """[(style_id, "Mao – Jahil"), ...] (label huruf latin), atau None kalau AivisSpeech tidak berjalan."""
    try:
        res = httpx.get(_url("/speakers"), timeout=timeout)
        res.raise_for_status()
    except httpx.HTTPError:
        return None
    voices = []
    for speaker in res.json():
        for style in speaker.get("styles", []):
            if style.get("type", "talk") == "talk":
                voices.append((str(style["id"]), voice_label(speaker["name"], style["name"])))
    return voices


def is_running() -> bool:
    try:
        return httpx.get(_url("/version"), timeout=1.0).status_code == 200
    except httpx.HTTPError:
        return False


def synthesize(text: str, voice: str, output) -> None:
    """Buat WAV dari teks Jepang. voice kosong = gaya suara pertama yang terpasang."""
    if not voice:
        voices = list_voices()
        if not voices:
            raise AivisError("AivisSpeech tidak berjalan atau belum ada model suara.")
        voice = voices[0][0]
    try:
        with httpx.Client(timeout=120) as client:
            query = client.post(_url("/audio_query"), params={"text": text, "speaker": voice})
            query.raise_for_status()
            audio = client.post(_url("/synthesis"), params={"speaker": voice}, json=query.json())
            audio.raise_for_status()
    except httpx.ConnectError as e:
        raise AivisError("AivisSpeech tidak berjalan. Buka aplikasi AivisSpeech dulu.") from e
    except httpx.HTTPStatusError as e:
        raise AivisError(f"AivisSpeech menolak permintaan ({e.response.status_code}): {e.response.text[:200]}") from e
    output.write_bytes(audio.content)
