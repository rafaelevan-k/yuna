"""Deteksi niat sederhana dari pesan user (tanpa LLM)."""
import os
import re
from dataclasses import dataclass

from app.services.files import list_uploaded_files
from app.services.profile import name_words
from app.services.rag.bm25 import tokenize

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
# Pesan yang menyinggung file / lampiran secara umum (tanpa menyebut namanya)
FILE_REFERENCE_PATTERN = re.compile(
    r"\b(file|berkas|dokumen|lampiran|attachment|gambar|foto|screenshot|tangkapan layar|pdf|slide|upload)\w*",
    re.IGNORECASE,
)
# Kata yang menunjuk balik ke hal yang sedang dibahas ("poin keduanya", "bagian tadi")
FOLLOWUP_PATTERN = re.compile(
    r"\b(tadi|tersebut|di ?atas|poin|bagian|halaman|bab|paragraf|baris|kolom|tabel|isinya|"
    r"lanjut(kan|in)?|selanjutnya|maksudnya|contohnya|kesimpulannya|intinya|jelasin lagi|jelaskan lagi)\b",
    re.IGNORECASE,
)
TOPIC_CHANGE_PATTERN = re.compile(
    r"\b(ganti topik|topik lain|bahas (yang )?lain|lupakan (file|dokumen|itu)|udah(an)? soal (file|itu))\b",
    re.IGNORECASE,
)
# Kata-kata obrolan ringan: pesan yang HANYA berisi kata ini tidak butuh konteks file/kode
SMALL_TALK_WORDS = {
    "halo", "hallo", "helo", "hai", "hay", "hi", "hello", "hey", "yo", "pagi", "siang", "sore", "malam",
    "selamat", "met", "good", "morning", "night", "makasih", "makasi", "makasihh", "thanks", "thank", "thx",
    "terima", "kasih", "tq", "oke", "ok", "okay", "okey", "sip", "siap", "mantap", "mantab", "keren", "nice",
    "wkwk", "wkwkwk", "haha", "hahaha", "hehe", "hihi", "lol", "yuna", "revs", "lagi", "apa", "kabar",
    "gimana", "bagaimana", "dong", "ya", "yah", "yaa", "iya", "nih", "deh", "kok", "sih", "aja", "kan",
    "baik", "bye", "dadah", "tidur", "dulu", "kamu", "aku", "udah", "sudah", "belum", "lho", "loh", "nggak",
    "gak", "ga", "tidak", "you", "how", "are", "what", "up", "sayang", "juga", "sama", "semua", "ngapain",
    "lu", "km", "kmu", "sehat", "selalu", "the", "kak", "bro",
}
# Kata umum bahasa Indonesia yang tidak menandakan topik (dipakai saat mencocokkan pesan dengan isi file)
EXTRA_STOPWORDS = {
    "tolong", "dong", "ya", "nya", "kah", "sih", "deh", "nih", "kok", "lagi", "juga", "bisa", "mau", "tahu",
    "tau", "gimana", "kenapa", "jelaskan", "jelasin", "coba", "aja", "kalau", "kalo", "tapi", "atau", "jadi",
    "udah", "sudah", "belum", "tidak", "nggak", "gak", "punya", "buat", "sama", "dari", "kan", "terus",
    "lalu", "seperti", "kayak", "banget", "sangat", "lebih", "paling", "bagus", "baik", "oke", "yuna", "revs",
}


@dataclass(frozen=True)
class FileIntent:
    kind: str                 # "list" | "file"
    filename: str | None = None


def _norm(name: str) -> str:
    """'07-Data_Pelanggan' → '07 data pelanggan' supaya cocok dengan cara orang mengetik."""
    return re.sub(r"[\s_\-]+", " ", name.lower()).strip()


def _match_score(file: str, lower: str, normalized: str, min_stem: int) -> int | None:
    name, stem = file.lower(), os.path.splitext(file.lower())[0]
    if name in lower:
        return len(name) + 1000            # nama lengkap paling diutamakan
    if len(stem) >= min_stem and (stem in lower or _norm(stem) in normalized):
        return len(stem)
    return None


def detect_file_intent(text: str, session_files: list[str] | None = None) -> FileIntent | None:
    """
    - "file apa saja yang sudah diupload"            → list
    - menyebut nama file                              → file itu (lampiran sesi ini diutamakan;
      file dari sesi lain hanya kalau namanya disebut cukup jelas)
    - "jelaskan isi file ini" / "ringkas dokumennya"  → lampiran TERBARU DI SESI INI saja
      (dulu: file terbaru dari semua sesi, sehingga lampiran sesi lain ikut terbaca)
    """
    if LIST_FILES_PATTERN.search(text):
        return FileIntent("list")

    session_files = session_files or []
    lower, normalized = text.lower(), _norm(text)

    candidates = []
    for f in session_files:
        if (score := _match_score(f, lower, normalized, min_stem=4)) is not None:
            candidates.append((score + 10_000, f))
    if not candidates:
        for f in list_uploaded_files():
            # Nama pendek seperti "jadwal" terlalu mudah muncul di obrolan biasa
            if (score := _match_score(f, lower, normalized, min_stem=8)) is not None:
                candidates.append((score, f))
    if candidates:
        return FileIntent("file", max(candidates)[1])

    if session_files and LATEST_FILE_PATTERN.search(text):
        return FileIntent("file", session_files[-1])
    return None


def needs_web_search(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in WEB_KEYWORDS)


# ------------------------------------------------------------------ relevansi konteks
def is_small_talk(text: str) -> bool:
    """Sapaan, terima kasih, atau obrolan ringan pendek yang tidak butuh konteks file/kode."""
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return True
    if len(words) > 8:
        return False
    names = name_words()
    return all(w in SMALL_TALK_WORDS or w in names or re.fullmatch(r"(w?k)+w?|(ha)+h?|(he)+h?", w) for w in words)


def refers_to_file(text: str) -> bool:
    return bool(FILE_REFERENCE_PATTERN.search(text))


def changes_topic(text: str) -> bool:
    return bool(TOPIC_CHANGE_PATTERN.search(text))


def content_terms(text: str) -> set[str]:
    skip = EXTRA_STOPWORDS | name_words()
    return {t for t in tokenize(text) if t not in skip and not t.isdigit()}


def is_followup(message: str, file_text: str = "") -> bool:
    """Apakah pesan ini masih membahas file yang baru saja dibahas?

    Ya kalau pesan menunjuk balik ("poin keduanya", "bagian tadi"), menyinggung file,
    atau kata-kata pentingnya ada di isi file. Sapaan dan pergantian topik → tidak."""
    if is_small_talk(message) or changes_topic(message):
        return False
    if FOLLOWUP_PATTERN.search(message) or refers_to_file(message):
        return True
    terms = content_terms(message)
    if not terms or not file_text:
        return False
    hits = len(terms & content_terms(file_text))
    return hits >= 2 or (hits == 1 and len(terms) <= 2)

