"""Penyimpanan & pembacaan file upload (data/uploads)."""
import base64
import csv
import os
import re
from pathlib import Path

from app.core.config import get_settings

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".php", ".html", ".css", ".json",
    ".vue", ".sql", ".xml", ".yml", ".yaml",
}
IMAGE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif",
}
ALLOWED_UPLOAD_EXTENSIONS = TEXT_EXTENSIONS | set(IMAGE_TYPES) | {".csv", ".pdf", ".xlsx"}

# Model cloud punya konteks besar, tapi tetap dibatasi supaya biaya wajar.
MAX_CHARS = 150_000


class UploadError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def uploads_dir() -> Path:
    d = get_settings().uploads_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ upload
def safe_filename(raw: str | None) -> str:
    """Buang path (../, C:\\), karakter aneh, dan batasi panjang nama."""
    name = os.path.basename((raw or "").replace("\\", "/"))
    stem, ext = os.path.splitext(name)
    stem = re.sub(r"[^\w\- ]", "_", stem).strip(" ._") or "upload"
    return f"{stem[:100]}{ext.lower()}"


def _unique_path(directory: Path, filename: str) -> Path:
    stem, ext = os.path.splitext(filename)
    candidate, n = directory / filename, 1
    while candidate.exists():
        candidate = directory / f"{stem} ({n}){ext}"
        n += 1
    return candidate


async def save_upload(upload) -> str:
    """Simpan UploadFile secara streaming. Return nama file akhir."""
    filename = safe_filename(upload.filename)
    ext = os.path.splitext(filename)[1]
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise UploadError(f"Tipe file '{ext or '?'}' tidak didukung.")

    directory = uploads_dir()
    path = _unique_path(directory, filename)
    if path.resolve().parent != directory.resolve():  # defense in depth
        raise UploadError("Nama file tidak valid.")

    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    size = 0
    try:
        with open(path, "wb") as f:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadError(f"File terlalu besar (maks {get_settings().max_upload_mb} MB).", 413)
                f.write(chunk)
    except UploadError:
        path.unlink(missing_ok=True)
        raise
    return path.name


def uploaded_path(filename: str) -> Path | None:
    """Path file upload dengan nama persis itu (tanpa pencarian mirip), atau None."""
    name = os.path.basename((filename or "").replace("\\", "/"))
    if not name or name != filename:
        return None
    path = uploads_dir() / name
    return path if path.is_file() and path.resolve().parent == uploads_dir().resolve() else None


def file_exists(filename: str) -> bool:
    return uploaded_path(filename) is not None


def list_uploaded_files() -> list[str]:
    """Nama file, urut dari yang paling lama ke paling baru."""
    files = [p for p in uploads_dir().iterdir() if p.is_file()]
    files.sort(key=lambda p: (p.stat().st_mtime_ns, p.name))
    return [p.name for p in files]


# ------------------------------------------------------------------ read
def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n\n[... dipotong: file terlalu panjang, {len(text):,} karakter total ...]"


def _resolve(filename: str) -> Path | None:
    filename = os.path.basename(filename or "")
    if not filename:
        return None
    path = uploads_dir() / filename
    if path.is_file():
        return path
    match = next((f for f in list_uploaded_files() if filename.lower() in f.lower()), None)
    return uploads_dir() / match if match else None


def read_text(filename: str, max_chars: int = MAX_CHARS) -> str:
    path = _resolve(filename)
    if path is None:
        return f"File '{filename}' tidak ditemukan di folder uploads."
    ext = path.suffix.lower()

    try:
        if ext in TEXT_EXTENSIONS:
            return _truncate(path.read_text(encoding="utf-8", errors="ignore"), max_chars)

        if ext == ".csv":
            with open(path, newline="", encoding="utf-8", errors="ignore") as f:
                rows = list(csv.reader(f))
            text = "\n".join(", ".join(r) for r in rows[:2000])
            if len(rows) > 2000:
                text += f"\n[... {len(rows) - 2000} baris lagi tidak ditampilkan ...]"
            return _truncate(text, max_chars)

        if ext == ".xlsx":
            import pandas as pd  # berat, import saat dibutuhkan saja
            return _truncate(pd.read_excel(path).head(500).to_string(), max_chars)

        if ext == ".pdf":
            from PyPDF2 import PdfReader
            reader = PdfReader(str(path))
            pages = [f"--- Halaman {i + 1} ---\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages)]
            return _truncate("\n".join(pages), max_chars)

        return "Format file belum didukung."
    except Exception as e:
        return f"Gagal membaca file: {e}"


def load_for_prompt(filename: str) -> tuple[str, list[dict]]:
    """Return (teks untuk system prompt, daftar gambar base64)."""
    path = _resolve(filename)
    if path is None:
        return f"(File '{filename}' tidak ditemukan.)\n", []

    media_type = IMAGE_TYPES.get(path.suffix.lower())
    if media_type:
        data = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
        note = f"=== FILE YANG DIMINTA ===\nGambar '{path.name}' dilampirkan di pesan user.\n"
        return note, [{"media_type": media_type, "data": data}]

    content = read_text(path.name)
    return f"=== ISI FILE YANG DIMINTA ({path.name}) ===\n{content}\n=== AKHIR FILE ===\n", []
