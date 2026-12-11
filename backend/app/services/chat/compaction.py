"""
Auto compact: meringkas pesan lama supaya riwayat yang dikirim ke model tetap kecil.

Kapan aktif
    Setelah Yuna selesai menjawab, kalau riwayat yang BELUM diringkas melebihi
    ambang (default 24k token, atau 1/4 konteks model kalau lebih kecil).

Apa yang terjadi
    Semua pesan kecuali 6 terakhir dirangkum (digabung dengan ringkasan
    sebelumnya) oleh model yang sama. Ringkasan disimpan per sesi; pesan yang
    sudah terwakili tidak dikirim lagi, tapi tetap ada di database & UI.

Kenapa di background
    Supaya jawaban tidak tertunda. Kalau ringkasan gagal, tidak ada yang
    berubah: riwayat tetap dipangkas biasa oleh budget.fit_history.
"""
import logging
import threading

from app.core.config import get_settings
from app.services import memory
from app.services.chat.budget import estimate_tokens, truncate_to_tokens
from app.services.llm import ProviderError, complete
from app.services.profile import who

logger = logging.getLogger(__name__)

KEEP_RECENT_MESSAGES = 6     # 3 giliran terakhir selalu dikirim utuh
MIN_MESSAGES_TO_COMPACT = 4  # tidak perlu meringkas 1-2 pesan
SUMMARY_MAX_TOKENS = 4000

SUMMARY_SYSTEM = "Kamu membuat catatan ringkas percakapan untuk asisten AI bernama Yuna. Tulis dalam bahasa Indonesia."
SUMMARY_PROMPT = """Ringkas percakapan antara {user} (pengguna) dan Yuna (asisten) di bawah ini menjadi catatan yang
akan dipakai Yuna untuk melanjutkan percakapan tanpa membaca ulang pesan aslinya.

Wajib dipertahankan:
- fakta tentang {user} (preferensi, rencana, konteks hidup/kuliah/kerja yang disebut)
- keputusan dan kesimpulan yang sudah disepakati
- detail teknis penting: nama file, path, nama fungsi, potongan kode kunci, pesan error, versi
- pertanyaan atau tugas yang belum selesai

Aturan: tulis sebagai poin-poin padat, maksimal sekitar 400 kata, jangan menambah informasi
yang tidak ada di percakapan, dan jangan menulis pembuka atau penutup.
{previous}
<percakapan>
{transcript}
</percakapan>"""

_compacting: set[str] = set()
_lock = threading.Lock()


def trigger_tokens(context_tokens: int) -> int:
    return min(get_settings().compact_trigger_tokens, context_tokens // 4)


def _split(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Pisahkan pesan lama (diringkas) dan pesan terbaru (tetap utuh).
    Bagian terbaru selalu diawali pesan user supaya urutan role tetap valid."""
    cut = max(0, len(rows) - KEEP_RECENT_MESSAGES)
    while cut > 0 and rows[cut]["role"] != "user":
        cut -= 1
    return rows[:cut], rows[cut:]


def compact(session_id: str, provider: str, model: str, context_tokens: int) -> bool:
    """Ringkas sekarang kalau perlu. Return True kalau ringkasan diperbarui."""
    summary, upto_id = memory.get_summary(session_id)
    rows = memory.get_history(session_id, limit=100_000, after_id=upto_id, with_ids=True)
    if sum(estimate_tokens(r["content"]) for r in rows) < trigger_tokens(context_tokens):
        return False

    older, _recent = _split(rows)
    if len(older) < MIN_MESSAGES_TO_COMPACT:
        return False

    user = who()
    transcript = "\n\n".join(f"{user if r['role'] == 'user' else 'Yuna'}: {r['content']}" for r in older)
    # Untuk model berkonteks kecil, sisakan ruang untuk instruksi & jawaban ringkasan
    transcript = truncate_to_tokens(transcript, max(1_000, context_tokens // 2 - SUMMARY_MAX_TOKENS))
    previous = f"\nRingkasan sebelumnya (gabungkan, jangan dibuang):\n{summary}\n" if summary else ""

    try:
        new_summary = complete(
            provider, model, SUMMARY_SYSTEM,
            SUMMARY_PROMPT.format(user=user, previous=previous, transcript=transcript),
            max_tokens=SUMMARY_MAX_TOKENS,
        )
    except ProviderError as e:
        logger.warning("Auto compact gagal untuk sesi %s: %s", session_id, e)
        return False
    if not new_summary:
        return False

    memory.set_summary(session_id, new_summary, older[-1]["id"])
    memory.set_context_used(session_id, None)  # riwayat mengecil → hitung ulang
    logger.info(
        "Auto compact sesi %s: %d pesan diringkas (≈%d → ≈%d token)",
        session_id, len(older),
        sum(estimate_tokens(r["content"]) for r in older), estimate_tokens(new_summary),
    )
    return True


def run_in_background(fn) -> None:
    """Dipisah supaya test bisa menjalankannya secara sinkron."""
    threading.Thread(target=fn, daemon=True, name="yuna-compact").start()


def maybe_compact_async(session_id: str, provider: str, model: str, context_tokens: int) -> None:
    with _lock:
        if session_id in _compacting:
            return
        _compacting.add(session_id)

    def job():
        try:
            compact(session_id, provider, model, context_tokens)
        except Exception:
            logger.exception("Auto compact error")
        finally:
            with _lock:
                _compacting.discard(session_id)

    run_in_background(job)
