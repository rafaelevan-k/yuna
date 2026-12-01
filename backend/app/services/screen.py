"""
"Yuna, lihat layarku": screenshot layar utama, hanya saat diminta.

Gambarnya disimpan ke folder upload (seperti gambar yang dilampirkan), jadi ikut
tampil di riwayat chat dan dikirim ke model sebagai gambar.
"""
import re
from datetime import datetime

from app.services.files import uploads_dir

MAX_WIDTH = 1600  # cukup jelas untuk dibaca model, hemat token

SCREEN_PATTERN = re.compile(
    r"\b(lihat|liat|lihatin|liatin|cek|check|periksa|baca|bacain|perhatikan)\s+(layar|screen)(ku|nya)?\b"
    r"|\b(apa|ada apa) (yang |yg )?(ada |muncul |tampil )?di layar(ku)?\b"
    r"|\b(look at|check|see|read) my screen\b",
    re.IGNORECASE,
)


class ScreenError(Exception):
    pass


def wants_screen(message: str) -> bool:
    return bool(SCREEN_PATTERN.search(message))


def capture() -> str:
    """Screenshot layar utama → nama file di folder upload."""
    try:
        from PIL import Image, ImageGrab
    except ImportError:
        raise ScreenError("Paket Pillow belum terpasang. Jalankan: pip install -r requirements.txt")
    try:
        image = ImageGrab.grab()
    except Exception as e:  # tidak ada layar (mis. server tanpa desktop)
        raise ScreenError(f"Layar tidak bisa diambil: {e}")
    if image.width > MAX_WIDTH:
        image = image.resize((MAX_WIDTH, round(image.height * MAX_WIDTH / image.width)), Image.LANCZOS)
    name = f"layar-{datetime.now():%Y%m%d-%H%M%S}.png"
    folder = uploads_dir()
    folder.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(folder / name, optimize=True)
    return name
