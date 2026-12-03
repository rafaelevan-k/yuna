"""
Perintah "putar / play / setel <lagu atau video>".

Urutan mencari:
1. File di folder Musik / Video Revs yang namanya cocok → dibuka dengan pemutar bawaan.
2. "... di spotify" → Spotify dibuka di halaman pencarian lagunya (Spotify tidak bisa
   langsung memutar dari luar tanpa login API, jadi Yuna bilang jujur harus diklik dulu).
3. Selain itu → video teratas hasil pencarian YouTube dibuka di browser dan langsung main.
   Kalau YouTube tidak bisa dihubungi, halaman hasil pencariannya yang dibuka.
"""
import json
import logging
import os
import re
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, quote_plus

import httpx

from app.services.system_actions.apps import _uri_registered
from app.services.system_actions.folders import known_folder

logger = logging.getLogger(__name__)

_PLAY_COMMAND = re.compile(
    r"^\s*(?:(?:hai|hei|hey|halo|yuna|tolong|coba|bisa|bisakah|please|pls|plis|minta|aku|mau|ingin|pengen|pengin)[\s,]+)*"
    r"(putar|putarin|putarkan|puter|puterin|play|mainkan|mainin|setel|setelin|stel|stelin)\s+(.+)$",
    flags=re.IGNORECASE | re.DOTALL,
)
# "buka lagu ...", "buka video ..." juga berarti memutar
_OPEN_MEDIA = re.compile(r"^(lagu|musik|music|video|mv|klip|film)\b\s*(.*)$", flags=re.IGNORECASE | re.DOTALL)

_VIDEO_WORDS = {"video", "mv", "klip", "film", "videonya"}
_MEDIA_WORDS = {"lagu", "lagunya", "musik", "music", "song", "audio", *_VIDEO_WORDS}
_TRAILING_WORDS = {
    "yuna", "dong", "donk", "ya", "yah", "yaa", "yuk", "deh", "sih", "please", "pls", "plis",
    "sekarang", "dulu", "aja", "saja", "bentar", "sebentar", "buat", "untuk", "aku", "untukku",
    "tolong", "revs", "kak",
}
_GENERIC = {"", "sesuatu", "apa", "apa aja", "apa saja", "random", "acak", "bebas", "yang enak", "yang bagus"}
_SOURCES = {"youtube": "youtube", "yt": "youtube", "spotify": "spotify"}

AUDIO_EXT = {".mp3", ".m4a", ".flac", ".wav", ".ogg", ".opus", ".aac", ".wma"}
VIDEO_EXT = {".mp4", ".mkv", ".webm", ".avi", ".mov", ".wmv", ".m4v"}
MAX_SCAN_FILES = 20_000  # folder musik besar: jangan sampai membuat Yuna lama menjawab

_YT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0 Safari/537.36",
    "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
}
_YT_VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"')
_YT_TITLE = re.compile(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"')


@dataclass(frozen=True)
class PlayRequest:
    query: str           # judul / penyanyi yang dicari
    video: bool          # minta video (bukan hanya lagu)
    source: str | None   # "youtube" / "spotify" / None (bebas)


def _words(text: str) -> list[str]:
    return [w.lower().strip(",.!?;:") for w in text.split()]


def parse_play(target: str, video: bool = False) -> PlayRequest | None:
    """'lagu Bohemian Rhapsody di spotify dong' → PlayRequest('Bohemian Rhapsody', False, 'spotify')."""
    words = target.split()
    source = None
    while words and _words(words[-1])[0] in _TRAILING_WORDS and len(words) > 1:
        words.pop()
    # "... di youtube" / "... pakai spotify" / "... lewat yt"
    if len(words) >= 2 and _words(words[-1])[0] in _SOURCES and _words(words[-2])[0] in {"di", "pakai", "pake", "lewat", "dari", "on", "via"}:
        source = _SOURCES[_words(words[-1])[0]]
        words = words[:-2]
    while words and _words(words[-1])[0] in _TRAILING_WORDS:
        words.pop()
    while words and _words(words[0])[0] in _MEDIA_WORDS:
        video = video or _words(words[0])[0] in _VIDEO_WORDS
        words.pop(0)
    query = " ".join(words).strip().strip("\"'").rstrip(",.!;:")
    if query.lower() in _GENERIC:
        query = ""
    return PlayRequest(query, video, source)


def extract_play_request(message: str) -> PlayRequest | None:
    """Hanya kalau pesan DIAWALI kata perintah ("putar ...", "tolong puterin lagu ..."). Pertanyaan tidak dihitung."""
    if "?" in message:
        return None
    match = _PLAY_COMMAND.match(message.strip())
    return parse_play(match.group(2)) if match else None


def media_from_open_target(target: str) -> PlayRequest | None:
    """'buka lagu Hati-Hati di Jalan' → PlayRequest; 'buka notepad' → None."""
    match = _OPEN_MEDIA.match(target.strip())
    if not match:
        return None
    return parse_play(match.group(0))


# ------------------------------------------------------------------ sumber
def _norm(text: str) -> list[str]:
    return re.findall(r"[0-9a-z]+", text.lower())


def find_local(query: str, video: bool) -> Path | None:
    """File di folder Musik/Video yang namanya memuat semua kata pencarian."""
    wanted = _norm(query)
    if not wanted:
        return None
    exts = VIDEO_EXT if video else AUDIO_EXT | VIDEO_EXT
    folders = [known_folder("videos"), known_folder("music")] if video else [known_folder("music"), known_folder("videos")]
    scanned = 0
    for folder in filter(None, folders):
        for root, _dirs, files in os.walk(folder):
            for name in files:
                scanned += 1
                if scanned > MAX_SCAN_FILES:
                    return None
                path = Path(root) / name
                if path.suffix.lower() in exts and all(w in _norm(path.stem) for w in wanted):
                    return path
    return None


def youtube_top(query: str, attempts: int = 2) -> tuple[str, str] | None:
    """(video_id, judul) video teratas di hasil pencarian YouTube, atau None kalau gagal."""
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    for _ in range(attempts):  # YouTube kadang mengirim halaman tanpa hasil; coba sekali lagi
        try:
            res = httpx.get(url, headers=_YT_HEADERS, timeout=8, follow_redirects=True)
            res.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Pencarian YouTube gagal: %s", e)
            return None
        video = _YT_VIDEO.search(res.text)
        if not video:
            continue
        title = _YT_TITLE.search(res.text, video.end(), video.end() + 5000)
        if not title:
            return video.group(1), query
        try:
            return video.group(1), json.loads(f'"{title.group(1)}"')
        except json.JSONDecodeError:
            return video.group(1), title.group(1)
    return None


def _open(target: str) -> None:
    if os.name == "nt":
        os.startfile(target)  # file media / URL https / URI spotify:, bukan input mentah user
    else:
        webbrowser.open(target)


# ------------------------------------------------------------------ perintah
def play(req: PlayRequest) -> str:
    if not req.query:
        return "Mau aku putarin lagu atau video apa, Revs? Sebut judul atau penyanyinya ya."
    what = "videonya" if req.video else "lagunya"

    if req.source is None:
        local = find_local(req.query, req.video)
        if local:
            try:
                _open(str(local))
                return f"Aku putar {local.name} dari folder kamu, Revs."
            except OSError as e:
                logger.warning("Gagal membuka file media: %s", e)

    if req.source == "spotify":
        if not _uri_registered("spotify"):
            return "Spotify belum terpasang di PC ini, Revs. Mau aku putarin dari YouTube aja?"
        try:
            _open(f"spotify:search:{quote(req.query)}")
        except OSError as e:
            return f"Gagal membuka Spotify: {e}"
        return f"Spotify udah aku buka di pencarian \"{req.query}\". Klik {what} yang kamu mau ya, aku belum bisa menekan play di Spotify."

    found = youtube_top(req.query)
    try:
        if found:
            video_id, title = found
            _open(f"https://www.youtube.com/watch?v={video_id}")
            return f"Aku putar \"{title}\" di YouTube, Revs."
        _open(f"https://www.youtube.com/results?search_query={quote_plus(req.query)}")
    except OSError as e:
        return f"Gagal membuka browser: {e}"
    return f"Aku nggak bisa langsung memilih videonya, jadi aku buka hasil pencarian \"{req.query}\" di YouTube."
