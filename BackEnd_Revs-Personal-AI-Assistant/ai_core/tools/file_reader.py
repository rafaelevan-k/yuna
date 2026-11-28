import os
import csv
import pandas as pd
from PyPDF2 import PdfReader

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UPLOAD_DIR = os.path.join(BASE_DIR, "api", "uploads")

def list_uploaded_files():
    if not os.path.exists(UPLOAD_DIR):
        return []
    files = [f for f in os.listdir(UPLOAD_DIR) if os.path.isfile(os.path.join(UPLOAD_DIR, f))]
    files.sort(key=lambda x: os.path.getmtime(os.path.join(UPLOAD_DIR, x)))
    return files

def read_file(filename: str, max_chars=4000) -> str:
    path = os.path.join(UPLOAD_DIR, filename)

    if not os.path.exists(path):
        # FUZZY SEARCH: Cari yang mirip kalau nama persis nggak ketemu
        all_files = list_uploaded_files()
        best_match = None
        for f in all_files:
            if filename.lower() in f.lower():
                best_match = f
                break
        
        if best_match:
            path = os.path.join(UPLOAD_DIR, best_match)
            filename = best_match # Update filename for extension check
        else:
            return f"File '{filename}' tidak ditemukan di folder uploads."

    ext = filename.lower().split(".")[-1]

    try:
        # TXT / CODE
        if ext in ["txt", "py", "js", "php", "html", "css", "json"]:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()[:max_chars]

        # CSV
        if ext == "csv":
            with open(path, newline="", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                rows = list(reader)[:50]
                return "\n".join(", ".join(r) for r in rows)
        
        # XLSX
        if ext == "xlsx":
            df = pd.read_excel(path)
            return df.head(20).to_string()

        # PDF
        if ext == "pdf":
            reader = PdfReader(path)
            text = ""
            for page in reader.pages[:5]:
                text += page.extract_text() or ""
            return text[:max_chars]

        return "Format file belum didukung."

    except Exception as e:
        return f"Gagal membaca file: {e}"