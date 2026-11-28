import csv
import os

import pandas as pd
from PyPDF2 import PdfReader

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPLOAD_DIR = os.path.join(BASE_DIR, "api", "uploads")

# Model cloud punya konteks besar, tapi tetap dibatasi supaya biaya wajar.
MAX_CHARS = 150_000
TEXT_EXTENSIONS = {"txt", "md", "py", "js", "ts", "php", "html", "css", "json", "vue", "sql", "xml", "yml", "yaml"}


def list_uploaded_files():
    if not os.path.exists(UPLOAD_DIR):
        return []
    files = [f for f in os.listdir(UPLOAD_DIR) if os.path.isfile(os.path.join(UPLOAD_DIR, f))]
    files.sort(key=lambda x: os.path.getmtime(os.path.join(UPLOAD_DIR, x)))
    return files


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n\n[... dipotong: file terlalu panjang, {len(text):,} karakter total ...]"


def read_file(filename: str, max_chars: int = MAX_CHARS) -> str:
    # Hanya nama file, tidak boleh keluar dari folder uploads
    filename = os.path.basename(filename or "")
    path = os.path.join(UPLOAD_DIR, filename)

    if not filename or not os.path.isfile(path):
        # Cari yang mirip kalau nama persis tidak ketemu
        match = next((f for f in list_uploaded_files() if filename.lower() in f.lower()), None) if filename else None
        if not match:
            return f"File '{filename}' tidak ditemukan di folder uploads."
        filename, path = match, os.path.join(UPLOAD_DIR, match)

    ext = filename.lower().rsplit(".", 1)[-1]

    try:
        if ext in TEXT_EXTENSIONS:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return _truncate(f.read(), max_chars)

        if ext == "csv":
            with open(path, newline="", encoding="utf-8", errors="ignore") as f:
                rows = list(csv.reader(f))
            text = "\n".join(", ".join(r) for r in rows[:2000])
            if len(rows) > 2000:
                text += f"\n[... {len(rows) - 2000} baris lagi tidak ditampilkan ...]"
            return _truncate(text, max_chars)

        if ext == "xlsx":
            df = pd.read_excel(path)
            return _truncate(df.head(500).to_string(), max_chars)

        if ext == "pdf":
            reader = PdfReader(path)
            pages = [f"--- Halaman {i + 1} ---\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages)]
            return _truncate("\n".join(pages), max_chars)

        return "Format file belum didukung."

    except Exception as e:
        return f"Gagal membaca file: {e}"
