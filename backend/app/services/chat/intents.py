"""Deteksi niat sederhana dari pesan user (tanpa LLM)."""
import os
import re
from dataclasses import dataclass

from app.services.files import list_uploaded_files

LIST_FILES_PATTERN = re.compile(
    r"\b(file|dokumen) apa( saja| aja)?\b"
    r"|\bdaftar (file|dokumen)\b"
    r"|\b(file|dokumen) yang (sudah |udah )?(di ?upload|diunggah)\b",
    re.IGNORECASE,
)
LATEST_FILE_PATTERN = re.compile(
    r"\b(bacakan|baca|ringkas|rangkum|jelaskan|apa isi|isi)\b.*"
    r"\b(file|dokumen|gambar|foto|ini|filenya|dokumennya|gambarnya)\b",
    re.IGNORECASE,
)
WEB_KEYWORDS = (
    "cari di internet", "cari di web", "cariin", "carikan", "search", "googling",
    "berita", "terbaru", "terkini", "hari ini", "minggu ini", "cuaca", "harga",
    "kurs", "skor", "jadwal", "pertandingan", "rilis", "update terbaru",
    "siapa presiden", "siapa ceo", "apa yang terjadi",
)


@dataclass(frozen=True)
class FileIntent:
    kind: str                 # "list" | "file"
    filename: str | None = None


def detect_file_intent(text: str) -> FileIntent | None:
    """
    - "file apa saja yang sudah diupload"     → list
    - menyebut nama file yang ada di uploads   → file itu
    - "jelaskan isi file ini" / "ringkas dokumennya" → file terbaru
    """
    if LIST_FILES_PATTERN.search(text):
        return FileIntent("list")

    files = list_uploaded_files()
    if not files:
        return None

    lower = text.lower()
    candidates = []
    for f in files:
        name, stem = f.lower(), os.path.splitext(f.lower())[0]
        if name in lower:
            candidates.append((len(name) + 1000, f))   # nama lengkap paling diutamakan
        elif len(stem) >= 4 and stem in lower:
            candidates.append((len(stem), f))
    if candidates:
        return FileIntent("file", max(candidates)[1])

    if LATEST_FILE_PATTERN.search(text):
        return FileIntent("file", files[-1])
    return None


def needs_web_search(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in WEB_KEYWORDS)
