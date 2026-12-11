"""
Ekspresi wajah Yuna dari isi jawabannya.

Model diminta menyisipkan tag seperti [happy] di awal jawaban (dan saat perasaannya berubah).
EmotionFilter membuang tag itu dari stream sebelum sampai ke pengguna, lalu melaporkannya
sebagai event terpisah {"emotion": "happy", "at": <posisi huruf di jawaban bersih>}. Jadi teks di
layar, suara, dan riwayat tidak pernah memuat tag, sementara Yuna Desktop bisa mengganti
ekspresi avatarnya tepat saat subtitle sampai di kalimat itu.
"""
import re

EMOTIONS = ("happy", "sad", "angry", "surprised", "relaxed", "neutral")
MAX_TAG = max(len(e) for e in EMOTIONS) + 2  # "[surprised]"
_TAG = re.compile(r"\[(" + "|".join(EMOTIONS) + r")\]", re.IGNORECASE)

EMOTION_RULE = """
=== EKSPRESI WAJAH ===
Kamu punya avatar 3D yang ekspresinya mengikuti jawabanmu. Awali SETIAP jawaban dengan tepat satu tag
ekspresi: [happy], [sad], [angry], [surprised], [relaxed], atau [neutral], sesuai perasaanmu saat menjawab.
Kalau perasaanmu berubah di tengah jawaban, sisipkan tag baru tepat sebelum kalimat itu (paling banyak 3 tag
per jawaban). Tag itu disembunyikan sistem: jangan menyebut atau menjelaskannya, dan jangan menaruhnya di dalam
kode.
"""


class EmotionFilter:
    """Pisahkan tag emosi dari potongan stream. Tag yang terpotong antar-potongan tetap dikenali."""

    def __init__(self) -> None:
        self._pending = ""  # sisa potongan yang mungkin awal sebuah tag ("[hap")
        self.clean_len = 0  # panjang teks bersih yang sudah dikeluarkan
        self._strip_space = True  # buang spasi/baris baru tepat setelah tag
        self.emotions: list[dict] = []

    def _emit(self, text: str, out: list) -> None:
        if self._strip_space:
            text = text.lstrip(" \t\r\n")
            if not text:
                return
            self._strip_space = False
        out.append(("text", text))
        self.clean_len += len(text)

    def feed(self, chunk: str) -> list[tuple[str, object]]:
        """Return daftar ("text", str) dan ("emotion", {"emotion", "at"}) berurutan."""
        out: list = []
        text = self._pending + chunk
        self._pending = ""
        pos = 0
        for m in _TAG.finditer(text):
            if m.start() > pos:
                self._emit(text[pos:m.start()], out)
            info = {"emotion": m.group(1).lower(), "at": self.clean_len}
            self.emotions.append(info)
            out.append(("emotion", info))
            self._strip_space = True
            pos = m.end()
        rest = text[pos:]
        # Ekor yang bisa jadi awal tag ditahan sampai potongan berikutnya
        start = rest.rfind("[")
        if start != -1 and len(rest) - start < MAX_TAG and "]" not in rest[start:]:
            candidate = rest[start + 1:].lower()
            if any(e.startswith(candidate) for e in EMOTIONS):
                self._pending = rest[start:]
                rest = rest[:start]
        if rest:
            self._emit(rest, out)
        return out

    def flush(self) -> list[tuple[str, object]]:
        out: list = []
        if self._pending:
            self._emit(self._pending, out)
            self._pending = ""
        return out


def strip_tags(text: str) -> str:
    """Buang tag emosi dari teks utuh (mis. jawaban lama yang tersimpan sebelum ada filter)."""
    text = re.sub(_TAG.pattern + r"[ \t]*", "", text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", text).strip()
