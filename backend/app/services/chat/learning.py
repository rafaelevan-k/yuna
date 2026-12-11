"""
Yuna mencatat sendiri hal penting tentang penggunanya dari obrolan (bisa dimatikan di Pengaturan).

Supaya hemat token, model hanya dipanggil kalau pesan terlihat seperti cerita tentang diri sendiri
("aku kerja di…", "aku nggak suka…", "kucingku namanya…"), di background setelah Yuna menjawab.
Model diminta mengabaikan hal sesaat dan data sensitif (password, nomor kartu, alamat lengkap).
"""
import json
import logging
import re
import threading

from app.services import profile
from app.services.llm import ProviderError, complete

logger = logging.getLogger(__name__)

MAX_NEW = 3
_SELF_TALK = re.compile(
    r"\b(?:aku|saya|gue|gw|gua)\s+(?:(?:nggak|ngga|gak|ga|tidak|enggak|kurang|lebih|paling|sangat|lagi|sedang|udah|sudah|"
    r"masih|baru|juga|tuh)\s+)*"
    r"(?:suka|benci|kerja|bekerja|kuliah|sekolah|tinggal|punya|alergi|lahir|umur|berumur|pengen|ingin|biasanya|"
    r"sering|jarang|vegetarian|pakai|pake|hobi|anak|asal|orang|seorang|lulusan|jurusan|mahasiswa|programmer|"
    r"developer|takut|fans|ngefans|mulai|berhenti|lagi\s+belajar|belajar)\b"
    r"|\b\w{3,}(?:ku|\s+aku|\s+saya)\s+(?:adalah|itu|namanya|bernama|ada|tanggal|lahir)\b"
    r"|\b(?:ulang\s+tahun|ultah|favorit|hobi)(?:ku|\s+aku|\s+saya)\b",
    re.IGNORECASE,
)

SYSTEM = "Kamu mencatat fakta jangka panjang tentang pengguna untuk asisten AI bernama Yuna. Jawab hanya dengan JSON."
PROMPT = """Pengguna bernama {name}.

Yang sudah Yuna ingat:
{known}

Pesan terbaru {name}:
<pesan>
{message}
</pesan>

Tulis fakta BARU tentang {name} dari pesan itu yang layak diingat lama: preferensi, kebiasaan, pekerjaan atau
kuliah, orang/hewan penting dan namanya, alergi, tanggal penting, tujuan jangka panjang.
Abaikan: hal sesaat ("lagi lapar", "lagi di jalan"), pertanyaan, hal yang sudah diingat, dan data sensitif
(password, PIN, nomor kartu/rekening/KTP, alamat lengkap, kesehatan yang sangat pribadi).
Tiap fakta satu kalimat pendek dalam bahasa Indonesia yang diawali "{name}". Paling banyak {limit}.
Balas JSON array string, atau [] kalau tidak ada. Contoh: ["{name} alergi udang", "{name} kuliah di jurusan informatika"]"""

_pending: set[str] = set()
_lock = threading.Lock()


def worth_learning(message: str) -> bool:
    return bool(_SELF_TALK.search(message))


def parse_facts(raw: str) -> list[str]:
    match = re.search(r"\[.*\]", raw or "", re.DOTALL)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except ValueError:
        return []
    return [i.strip() for i in items if isinstance(i, str) and 3 <= len(i.strip()) <= profile.FACT_MAX][:MAX_NEW]


def learn(message: str, provider: str, model: str) -> list[dict]:
    """Panggil model untuk mencari fakta baru dari pesan ini dan simpan. Return yang tersimpan."""
    known = "\n".join(f"- {f['text']}" for f in profile.list_facts()) or "(belum ada)"
    try:
        raw = complete(
            provider, model, SYSTEM,
            PROMPT.format(name=profile.who(), known=known, message=message[:2000], limit=MAX_NEW),
            max_tokens=600,
        )
    except ProviderError as e:
        logger.warning("Belajar otomatis gagal: %s", e)
        return []
    saved = []
    for text in parse_facts(raw):
        try:
            if fact := profile.add_fact(text, source="auto"):
                saved.append(fact)
        except profile.ProfileError:
            continue
    return saved


def run_in_background(fn) -> None:
    """Dipisah supaya test bisa menjalankannya secara sinkron."""
    threading.Thread(target=fn, daemon=True, name="yuna-learn").start()


def maybe_learn_async(session_id: str, message: str, provider: str, model: str) -> None:
    if not worth_learning(message) or not profile.auto_learn_enabled():
        return
    with _lock:
        if session_id in _pending:
            return
        _pending.add(session_id)

    def job():
        try:
            learn(message, provider, model)
        except Exception:
            logger.exception("Belajar otomatis error")
        finally:
            with _lock:
                _pending.discard(session_id)

    run_in_background(job)
