"""
Perintah "putar / play / setel <lagu atau video>".

Kalau Revs tidak menyebut tempatnya ("setel lagu X"), Yuna bertanya dulu mau diputar di mana:
file di folder Musik (kalau ada yang cocok), Spotify / Apple Music (kalau terpasang), atau YouTube.
Video selalu dari YouTube. Kalau pilihannya cuma satu, langsung diputar.

- File lokal → dibuka dengan pemutar bawaan.
- Spotify → lagu yang paling cocok langsung diputar lewat link spotify:track:.
- Apple Music → halaman lagunya dibuka, lalu play ditekan lewat UI Automation (apple_music.py).
- Kalau lagunya tidak ketemu, aplikasinya dibuka di halaman pencarian dan Revs yang mengklik.
- YouTube → video teratas hasil pencarian dibuka di browser dan langsung main. Kalau YouTube
  tidak bisa dihubungi, halaman hasil pencariannya yang dibuka.
"""
import json
import logging
import os
import re
import webbrowser
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import quote, quote_plus

import httpx

from app.services.profile import name_words, who
from app.services.system_actions import apple_music
from app.services.system_actions.apps import _uri_registered
from app.services.system_actions.choice import Option
from app.services.system_actions.folders import known_folder

logger = logging.getLogger(__name__)

_PLAY_COMMAND = re.compile(
    r"^\s*(?:(?:hai|hei|hey|halo|yuna|tolong|coba|bisa|bisakah|please|pls|plis|minta|aku|mau|ingin|pengen|pengin)[\s,]+)*"
    r"(putar|putarin|putarkan|puter|puterin|play|mainkan|mainin|setel|setelin|stel|stelin)\s+(.+)$",
    flags=re.IGNORECASE | re.DOTALL,
)
# Suku kata pertama kadang terpotong rekaman ("putar lagu" → "tar lagu", "setel lagu" → "tel lagu"):
# masih dianggap perintah, asal langsung diikuti "lagu/musik/video" supaya tidak salah tangkap
_CLIPPED_PLAY = re.compile(
    r"^\s*(?:tar|ter|tal|tel|tell|stel|tarin|terin|telin)\s+((?:lagu|musik|video|mv)\b.+)$",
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
_SOURCES = {
    "youtube": "youtube", "yt": "youtube", "spotify": "spotify",
    "apple music": "applemusic", "applemusic": "applemusic", "itunes": "applemusic",
}
_SOURCE_PREFIX = {"di", "pakai", "pake", "lewat", "dari", "on", "via"}

# Aplikasi musik: (nama, skema URI yang menandakan terpasang, URL pencarian, nama panggilan)
MUSIC_APPS = {
    "spotify": ("Spotify", "spotify", lambda q: f"spotify:search:{quote(q)}", ("spotify",)),
    "applemusic": ("Apple Music", "musics", lambda q: f"musics://music.apple.com/search?term={quote(q)}",
                   ("apple", "itunes")),
}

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
    source: str | None   # "youtube" / "spotify" / "applemusic" / "local" / None (belum dipilih)


def _words(text: str) -> list[str]:
    return [w.lower().strip(",.!?;:") for w in text.split()]


def parse_play(target: str, video: bool = False) -> PlayRequest | None:
    """'lagu Bohemian Rhapsody di spotify dong' → PlayRequest('Bohemian Rhapsody', False, 'spotify')."""
    words = target.split()
    source = None
    while words and _words(words[-1])[0] in (_TRAILING_WORDS | name_words()) and len(words) > 1:
        words.pop()
    # "... di youtube" / "... pakai spotify" / "... lewat apple music"
    for size in (2, 1):
        if len(words) > size and _words(words[-size - 1])[0] in _SOURCE_PREFIX:
            name = " ".join(_words(" ".join(words[-size:])))
            if name in _SOURCES:
                source = _SOURCES[name]
                words = words[:-size - 1]
                break
    while words and _words(words[-1])[0] in (_TRAILING_WORDS | name_words()):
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
    if match:
        return parse_play(match.group(2))
    clipped = _CLIPPED_PLAY.match(message.strip())
    return parse_play(clipped.group(1)) if clipped else None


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
def _play_local(path: Path) -> str | None:
    try:
        _open(str(path))
    except OSError as e:
        logger.warning("Gagal membuka file media: %s", e)
        return None
    return f"Aku putar {path.name} dari folder kamu, {who()}."


def _relevant(query: str, found: str) -> bool:
    """Hasil pencarian memang lagu yang diminta: sebagian besar kata judulnya ada."""
    wanted = _norm(query)
    have = set(_norm(found))
    return bool(wanted) and sum(w in have for w in wanted) / len(wanted) >= 0.6


_SPOTIFY_TRACK = re.compile(r"open\.spotify\.com/(?:intl-[a-z-]+/)?track/([A-Za-z0-9]{22})")
_SPOTIFY_TITLE = re.compile(
    r"^(.+?) - (?:song and lyrics|song, lyrics, and music video|lagu dan lirik) (?:by|oleh) (.+?)(?: \| Spotify)?$",
    flags=re.IGNORECASE,
)


def spotify_track(query: str) -> tuple[str, str] | None:
    """(track_id, "Judul - Penyanyi") lagu teratas di Spotify, dicari lewat web (tanpa login API)."""
    try:
        from ddgs import DDGS

        with DDGS(timeout=8) as ddgs:
            results = list(ddgs.text(f"{query} site:open.spotify.com/track", max_results=5))
    except Exception as e:
        logger.warning("Pencarian Spotify gagal: %s", e)
        return None
    for r in results:
        track = _SPOTIFY_TRACK.search(r.get("href") or "")
        title = (r.get("title") or "").strip()
        if not track or not _relevant(query, title):
            continue
        m = _SPOTIFY_TITLE.match(title)
        return track.group(1), f"{m.group(1)} - {m.group(2)}" if m else title.removesuffix(" | Spotify")
    return None


def apple_song(query: str) -> tuple[str, str, str] | None:
    """(link lagu untuk aplikasi Apple Music, "Judul - Penyanyi", "Judul") lewat iTunes Search API (publik)."""
    try:
        res = httpx.get("https://itunes.apple.com/search",
                        params={"term": query, "entity": "song", "limit": 5, "country": "id"}, timeout=8)
        res.raise_for_status()
        results = res.json().get("results", [])
    except (httpx.HTTPError, ValueError) as e:
        logger.warning("Pencarian Apple Music gagal: %s", e)
        return None
    for r in results:
        name = f"{r.get('trackName', '')} - {r.get('artistName', '')}"
        url = r.get("trackViewUrl") or ""
        if url.startswith("https://music.apple.com/") and _relevant(query, name):
            url = re.sub(r"[?&]uo=\d+", "", url)
            return "musics://" + url.removeprefix("https://"), name, r.get("trackName", "")
    return None


def _play_in_app(req: PlayRequest) -> str:
    """
    Spotify: lagu yang paling cocok langsung diputar (link spotify:track: memutar otomatis).
    Apple Music: halaman lagunya dibuka (link-nya tidak memutar otomatis), lalu tombol
    'Play "<judul>"' ditekan lewat UI Automation. Kalau gagal, Revs tinggal klik play.
    Kalau lagunya tidak ketemu, aplikasinya dibuka di halaman pencarian.
    """
    label, scheme, search_url, _ = MUSIC_APPS[req.source]
    if not _uri_registered(scheme):
        return f"{label} belum terpasang di PC ini, {who()}. Mau aku putarin dari YouTube aja?"
    what = "videonya" if req.video else "lagunya"
    try:
        if req.source == "spotify" and (track := spotify_track(req.query)):
            _open(f"spotify:track:{track[0]}")
            return f"Aku putar \"{track[1]}\" di Spotify, {who()}."
        if req.source == "applemusic" and (song := apple_song(req.query)):
            _open(song[0])
            if apple_music.play_track(song[2]):
                return f"Aku putar \"{song[1]}\" di Apple Music, {who()}."
            return (f"Apple Music udah aku buka di lagu \"{song[1]}\", "
                    "tapi play-nya belum berhasil aku tekan. Tinggal klik play ya.")
        _open(search_url(req.query))
    except OSError as e:
        return f"Gagal membuka {label}: {e}"
    return (f"Aku nggak nemu lagunya persis, jadi {label} aku buka di pencarian \"{req.query}\". "
            f"Klik {what} yang kamu mau ya.")


def play_options(req: PlayRequest) -> list[Option]:
    """
    Tempat memutar yang bisa dipilih kalau Revs belum menyebutnya.
    [] = tidak perlu bertanya (sudah disebut, video, atau cuma ada YouTube).
    """
    if not req.query or req.video or req.source:
        return []
    options = []
    local = find_local(req.query, video=False)
    if local:
        options.append(Option(f"File di PC kamu: {local.name}",
                              lambda: _play_local(local) or play(replace(req, source="youtube")),
                              ("file", "pc", "lokal", "folder", "komputer")))
    for key, (label, scheme, _, aliases) in MUSIC_APPS.items():
        if _uri_registered(scheme):
            options.append(Option(label, lambda k=key: play(replace(req, source=k)), aliases))
    options.append(Option("YouTube", lambda: play(replace(req, source="youtube")), ("yt",)))
    return options if len(options) > 1 else []


def play(req: PlayRequest) -> str:
    """Putar sekarang. source None = file lokal kalau ada, selain itu YouTube."""
    if not req.query:
        return f"Mau aku putarin lagu atau video apa, {who()}? Sebut judul atau penyanyinya ya."

    if req.source is None:
        local = find_local(req.query, req.video)
        if local and (reply := _play_local(local)):
            return reply

    if req.source in MUSIC_APPS:
        return _play_in_app(req)

    found = youtube_top(req.query)
    try:
        if found:
            video_id, title = found
            _open(f"https://www.youtube.com/watch?v={video_id}")
            return f"Aku putar \"{title}\" di YouTube, {who()}."
        _open(f"https://www.youtube.com/results?search_query={quote_plus(req.query)}")
    except OSError as e:
        return f"Gagal membuka browser: {e}"
    return f"Aku nggak bisa langsung memilih videonya, jadi aku buka hasil pencarian \"{req.query}\" di YouTube."
