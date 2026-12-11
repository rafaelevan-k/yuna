"""
Judul sesi otomatis.

1. Pesan pertama dikirim  → judul sementara dari potongan pesan itu (langsung).
2. Yuna selesai menjawab  → model membuat judul singkat 2–6 kata di background.
3. User mengganti judul   → sumbernya "manual" dan tidak pernah ditimpa lagi.
"""
import logging
import re
import threading

from app.services import memory
from app.services.llm import ProviderError, complete
from app.services.profile import who

logger = logging.getLogger(__name__)

TITLE_SYSTEM = "Kamu memberi judul singkat untuk percakapan. Jawab hanya dengan judulnya."
TITLE_PROMPT = """Buat judul untuk percakapan berikut.

Aturan: 2–6 kata, bahasa yang sama dengan percakapan, sebut topik spesifiknya (bukan "Pertanyaan" atau
"Percakapan"), huruf kapital hanya di awal kata pertama dan nama diri, tanpa tanda kutip, tanpa emoji,
tanpa titik di akhir.

{user}: {question}
Yuna: {answer}"""

_pending: set[str] = set()
_lock = threading.Lock()


def clean_title(raw: str) -> str:
    """Ambil baris pertama, buang kutip/awalan/titik akhir yang sering ditambahkan model."""
    junk = " \"'`*#“”‘’"
    line = next((ln for ln in raw.strip().splitlines() if ln.strip()), "").strip(junk)
    line = re.sub(r"^(judul|title)\s*:\s*", "", line, flags=re.IGNORECASE)
    line = line.strip(junk).rstrip(".").strip(junk)
    return line[: memory.TITLE_MAX_CHARS].strip()


def generate_title(session_id: str, provider: str, model: str) -> bool:
    session = memory.get_session(session_id)
    if not session or session["title_source"] != "auto":
        return False
    first = memory.get_history(session_id, limit=100_000)[:2]
    question = next((m["content"] for m in first if m["role"] == "user"), "")
    answer = next((m["content"] for m in first if m["role"] == "assistant"), "")
    if not question or not answer:
        return False

    try:
        raw = complete(
            provider, model, TITLE_SYSTEM,
            TITLE_PROMPT.format(user=who(), question=question[:1500], answer=answer[:1500]),
            max_tokens=1000,
        )
    except ProviderError as e:
        logger.warning("Judul otomatis gagal untuk sesi %s: %s", session_id, e)
        return False

    title = clean_title(raw)
    # Jangan menimpa kalau user sudah mengganti judul selama model bekerja
    current = memory.get_session(session_id)
    if not title or not current or current["title_source"] != "auto":
        return False
    return memory.set_title(session_id, title, "smart")


def run_in_background(fn) -> None:
    """Dipisah supaya test bisa menjalankannya secara sinkron."""
    threading.Thread(target=fn, daemon=True, name="yuna-title").start()


def maybe_title_async(session_id: str, provider: str, model: str) -> None:
    session = memory.get_session(session_id)
    if not session or session["title_source"] != "auto":
        return
    with _lock:
        if session_id in _pending:
            return
        _pending.add(session_id)

    def job():
        try:
            generate_title(session_id, provider, model)
        except Exception:
            logger.exception("Judul otomatis error")
        finally:
            with _lock:
                _pending.discard(session_id)

    run_in_background(job)
