import datetime
import platform

from ai_core.tools.file_reader import list_uploaded_files


def get_system_time_context() -> str:
    now = datetime.datetime.now()
    return (
        f"Tanggal: {now.strftime('%A, %d %B %Y')}\n"
        f"Jam: {now.strftime('%H:%M')}"
    )


def get_uploaded_files_context() -> str:
    files = list_uploaded_files()
    if not files:
        return "File yang diupload: (belum ada)"
    return "File yang diupload (isi hanya dibaca kalau diminta):\n" + "\n".join(f"- {f}" for f in files)


def build_system_context() -> str:
    return f"""=== KONTEKS SISTEM ===
OS: {platform.system()} {platform.release()}
{get_system_time_context()}
{get_uploaded_files_context()}
=== AKHIR KONTEKS SISTEM ===
"""
