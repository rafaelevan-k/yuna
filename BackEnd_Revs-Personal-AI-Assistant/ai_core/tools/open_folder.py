import os
import platform

BASE_DIR = os.path.abspath(".")

def open_folder(path: str) -> str:
    abs_path = os.path.abspath(path)

    if not abs_path.startswith(BASE_DIR):
        return "Akses folder di luar project tidak diizinkan."

    if not os.path.isdir(abs_path):
        return "Folder tidak ditemukan."

    try:
        if platform.system() == "Windows":
            os.startfile(abs_path)
        else:
            os.system(f'open "{abs_path}"')

        return f"Folder {path} berhasil dibuka."
    except Exception as e:
        return f"Gagal membuka folder: {e}"
