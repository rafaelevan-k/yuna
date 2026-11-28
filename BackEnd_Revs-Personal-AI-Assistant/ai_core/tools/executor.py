import os

from ai_core.tools.open_app import open_app
from ai_core.tools.permissions import classify_target


def open_path(target: str) -> str | None:
    """
    Buka aplikasi (whitelist) atau file/folder yang aman.
    Return None kalau target bukan sesuatu yang bisa dibuka, supaya pesan
    diteruskan ke alur berikutnya (baca file / chat biasa).
    Tidak pernah memakai shell dengan input dari user.
    """
    kind, value = classify_target(target)

    if kind == "NONE":
        return None
    if kind == "DENIED":
        return value
    if kind == "APP":
        return open_app(value)

    try:
        os.startfile(value)  # hanya file data / folder, sudah difilter
        return f"Berhasil membuka: {value}"
    except Exception as e:
        return f"Gagal membuka: {e}"
