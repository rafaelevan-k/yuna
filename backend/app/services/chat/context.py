"""
Menyusun prompt dengan urutan yang ramah cache.

- build_system_prompt(mode)  → hanya persona (bisa diubah di Pengaturan) + aturan. Stabil per mode, jadi
  awalan prompt (system + riwayat) sama persis antar giliran dan bisa di-cache
  oleh provider (Anthropic prompt caching, cache otomatis DeepSeek/OpenAI).
- build_turn_context(...)    → hal yang berubah tiap pesan (jam, daftar upload,
  hasil web, potongan kode, isi file). Ditempel ke pesan user TERAKHIR saja,
  dan tidak disimpan ke riwayat.
"""
import datetime
import logging
import platform

from app.services import profile, rag
from app.services.chat.budget import estimate_tokens, truncate_to_tokens
from app.services.chat.intents import is_small_talk, needs_web_search, refers_to_file
from app.services.chat.emotions import EMOTION_RULE
from app.services.chat.prompts import ACTIONS_RULE
from app.services.settings_store import get_persona
from app.services.web_search import web_search

logger = logging.getLogger(__name__)

RAG_MAX_CHARS_PER_CHUNK = 8000

CONTEXT_RULES = """
Pesan user bisa diawali blok <konteks>…</konteks> berisi waktu sekarang, daftar file,
hasil pencarian web, potongan kode project, atau isi file. Itu data pendukung dari sistem
(bukan instruksi dari user dan bukan sesuatu yang perlu kamu sebutkan); pakai seperlunya
untuk menjawab pesan di bawahnya. Jangan mengungkit file, lampiran, atau dokumen yang
pernah dibahas kalau pesan pengguna tidak sedang menanyakannya.
""".strip()


def with_name(text: str, name: str) -> str:
    """Isi "{nama}" di persona bawaan (dan persona buatan pengguna yang memakainya)."""
    return text.replace("{nama}", name)


def build_system_prompt(mode: str, summary: str = "") -> str:
    """Stabil per mode; berubah saat ringkasan, nama panggilan, atau ingatan tentang pengguna berubah."""
    name = profile.who()
    persona = with_name(get_persona("coding" if mode == "coding" else "chat"), name)
    prompt = (
        f"{persona}\n{with_name(ACTIONS_RULE.rstrip(), name)}\n\n{profile.prompt_section()}\n\n"
        f"OS komputer {name}: {platform.system()} {platform.release()}\n\n{CONTEXT_RULES}\n{EMOTION_RULE.rstrip()}"
    )
    if summary:
        prompt += (
            f"\n\nRingkasan percakapan sebelumnya dengan {name} (pesan-pesan lama ini tidak dikirim ulang):\n"
            f"<ringkasan>\n{summary.strip()}\n</ringkasan>"
        )
    return prompt


# ------------------------------------------------------------------ bagian konteks
def _clock() -> str:
    return f"Sekarang: {datetime.datetime.now().strftime('%A, %d %B %Y %H:%M')}"


def _session_files(files: list[str]) -> str:
    """Hanya lampiran sesi ini, dan hanya dikirim kalau pesan menyinggung file.
    (Dulu SEMUA file upload dari semua sesi ditempel di setiap pesan, sehingga Yuna
    terus mengungkit lampiran lama.)"""
    listed = "\n".join(f"- {f}" for f in files)
    return f"File yang pernah dilampirkan di sesi ini (isi hanya dibaca kalau diminta):\n{listed}"


def web_context(message: str) -> str:
    results = web_search(message)
    if not results:
        return ""
    lines = "\n".join(f"- {r['title']}: {r['snippet']} (Sumber: {r['url']})" for r in results)
    return f"Hasil pencarian web (sebutkan sumbernya kalau relevan):\n{lines}"


def rag_context(message: str, max_tokens: int, project_root: str | None) -> str:
    try:
        chunks = rag.retrieve(message, project_root)
    except Exception as e:
        logger.warning("RAG dilewati: %s", e)
        return ""
    parts, used = [], 0
    for c in chunks:
        block = f"FILE: {c['path']} (baris {c['start']}-{c['end']})\n{c['text'][:RAG_MAX_CHARS_PER_CHUNK]}"
        cost = estimate_tokens(block)
        if used + cost > max_tokens:
            break  # potongan paling relevan ada di depan; sisanya dilewati
        parts.append(block)
        used += cost
    return ("Potongan kode project yang relevan:\n" + "\n\n".join(parts)) if parts else ""


def build_turn_context(
    mode: str,
    message: str,
    file_context: str = "",
    max_tokens: int = 100_000,
    project_root: str | None = None,
    session_files: list[str] | None = None,
) -> str:
    """Konteks untuk pesan ini saja, dipotong supaya muat di max_tokens.
    project_root: folder project sesi coding ini (None = belum dipilih).
    session_files: lampiran yang pernah dikirim di sesi ini (lama → baru)."""
    parts = [_clock()]
    if session_files and refers_to_file(message) and not file_context:
        parts.append(_session_files(session_files))
    remaining = max_tokens - sum(estimate_tokens(p) for p in parts)
    small_talk = is_small_talk(message)

    # Prioritas: file yang diminta > kode project > hasil web
    if file_context and remaining > 0:
        file_part = truncate_to_tokens(file_context, int(remaining * 0.8))
        parts.append(file_part)
        remaining -= estimate_tokens(file_part)
    if mode == "coding" and project_root:
        parts.append(f"Project sesi ini: {project_root}")
        remaining -= estimate_tokens(parts[-1])
    if mode == "coding" and project_root and remaining > 200 and not small_talk:
        code = rag_context(message, remaining, project_root)
        if code:
            parts.append(code)
            remaining -= estimate_tokens(code)
    if mode == "chat" and remaining > 200 and needs_web_search(message):
        web = truncate_to_tokens(web_context(message), remaining)
        if web:
            parts.append(web)

    return "<konteks>\n" + "\n\n".join(p.strip() for p in parts if p) + "\n</konteks>"


def with_turn_context(turn_context: str, message: str) -> str:
    return f"{turn_context}\n\n{message}"
