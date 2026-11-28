import os
import platform

BASE_DIR = os.path.abspath(".")

def open_file(path: str) -> str:
    abs_path = os.path.abspath(path)

    if not abs_path.startswith(BASE_DIR):
        return "Akses file di luar project tidak diizinkan."

    if not os.path.exists(abs_path):
        return "File tidak ditemukan."

    try:
        if platform.system() == "Windows":
            os.startfile(abs_path)
        else:
            os.system(f'open "{abs_path}"')

        return f"File {path} berhasil dibuka."
    except Exception as e:
        return f"Gagal membuka file: {e}"
