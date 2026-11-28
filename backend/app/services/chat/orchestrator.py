"""
Alur utama satu pesan chat, dikirim ke frontend sebagai Server-Sent Events.

1. Perintah buka app/path  → dijalankan langsung tanpa LLM
2. "file apa saja?"        → dijawab langsung
3. Selain itu              → system prompt stabil + riwayat (dipangkas sesuai
                             anggaran token) + pesan user yang diberi <konteks>
                             → stream dari LLM
"""
import logging
import threading
import time
from typing import Iterator

from app.core.config import get_settings
from app.services import memory
from app.services.chat import compaction
from app.services.chat.budget import Budget, estimate_tokens, fit_history, output_reserve
from app.services.chat.context import build_system_prompt, build_turn_context, with_turn_context
from app.services.chat.intents import detect_file_intent
from app.services.files import list_uploaded_files, load_for_prompt
from app.services.llm import ProviderError, stream_reply
from app.services.settings_store import SettingsError, get_model_config, get_provider_config, is_auto_compact
from app.services.system_actions import handle_open_command

logger = logging.getLogger(__name__)

END_EVENT = "event: end\ndata: [DONE]\n\n"

# File yang sedang dibahas tetap ikut dikirim untuk beberapa pertanyaan lanjutan
FILE_FOLLOWUP_TURNS = 3
_active_files: dict[str, dict] = {}

# Satu jawaban per sesi pada satu waktu (mis. Yuna terbuka di dua tab)
_busy_sessions: dict[str, float] = {}
_busy_lock = threading.Lock()


def sse(text: str, event: str | None = None) -> str:
    """Satu event SSE. event=None → "message" (potongan jawaban), "error" → pesan gagal."""
    head = f"event: {event}\n" if event else ""
    return head + "data: " + text.replace("\n", "\ndata: ") + "\n\n"


def build_messages(history: list[dict], message: str, images: list[dict]) -> list[dict]:
    """Riwayat DB → pesan valid: role selang-seling user/assistant, dimulai dari user."""
    msgs: list[dict] = []
    for m in [*history, {"role": "user", "content": message}]:
        if m["role"] not in ("user", "assistant") or not m["content"]:
            continue
        if msgs and msgs[-1]["role"] == m["role"]:
            msgs[-1]["content"] += "\n\n" + m["content"]
        else:
            msgs.append({"role": m["role"], "content": m["content"]})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    if images:
        msgs[-1]["images"] = images
    return msgs


# ------------------------------------------------------------------ sesi
def _try_claim(session_id: str) -> bool:
    stale_after = get_settings().request_timeout_s + 30
    with _busy_lock:
        started = _busy_sessions.get(session_id)
        if started and time.monotonic() - started < stale_after:
            return False
        _busy_sessions[session_id] = time.monotonic()
        return True


def _release(session_id: str) -> None:
    with _busy_lock:
        _busy_sessions.pop(session_id, None)


def _requested_file(session_id: str, message: str) -> tuple[str, list[dict]] | None:
    """File yang diminta di pesan ini, atau file yang masih dibahas dari pesan sebelumnya."""
    intent = detect_file_intent(message)
    if intent and intent.kind == "file":
        _active_files[session_id] = {"filename": intent.filename, "remaining": FILE_FOLLOWUP_TURNS}
        name = intent.filename
    elif (active := _active_files.get(session_id)) and active["remaining"] > 0:
        active["remaining"] -= 1
        name = active["filename"]
    else:
        _active_files.pop(session_id, None)
        return None
    try:
        return load_for_prompt(name)
    except Exception as e:
        return f"(Gagal membaca file {name}: {e})\n", []


# ------------------------------------------------------------------ alur
def _direct_reply(session_id: str, message: str, reply: str) -> Iterator[str]:
    memory.add_message(session_id, "user", message)
    memory.add_message(session_id, "assistant", reply)
    yield sse(reply)
    yield END_EVENT


def chat_stream(message: str, mode: str, session_id: str) -> Iterator[str]:
    yield ": connected\n\n"
    if not _try_claim(session_id):
        yield sse("Yuna masih menjawab pesan sebelumnya di sesi ini. Tunggu sebentar ya.", event="error")
        yield END_EVENT
        return
    try:
        yield from _chat(message, mode, session_id)
    finally:
        _release(session_id)


def _chat(message: str, mode: str, session_id: str) -> Iterator[str]:
    # 1️⃣ Perintah buka app / path
    result = handle_open_command(message)
    if result is not None:
        yield from _direct_reply(session_id, message, result)
        return

    # 2️⃣ Daftar file
    intent = detect_file_intent(message)
    if intent and intent.kind == "list":
        files = list_uploaded_files()
        reply = ("File yang sudah diupload:\n" + "\n".join(f"- {f}" for f in files)) if files \
            else "Belum ada file yang diupload, Revs."
        yield from _direct_reply(session_id, message, reply)
        return

    # 3️⃣ LLM
    cfg = get_model_config()
    try:
        provider = get_provider_config(cfg["provider"])
        kind, context_tokens = provider["kind"], provider["context_tokens"]
    except SettingsError:
        kind, context_tokens = "openai_compatible", 32_000  # stream_reply akan melaporkan errornya

    file_context, images = _requested_file(session_id, message) or ("", [])
    auto_compact = is_auto_compact()
    summary, summarized_upto = memory.get_summary(session_id) if auto_compact else ("", 0)
    system = build_system_prompt(mode, summary)
    budget = Budget(
        context_tokens=context_tokens,
        reserve=output_reserve(kind, mode, context_tokens),
        system_tokens=estimate_tokens(system),
        message_tokens=estimate_tokens(message),
        history_cap=get_settings().history_token_budget,
    )
    turn_context = build_turn_context(mode, message, file_context, budget.turn_context_tokens)
    history = fit_history(
        memory.get_history(session_id, limit=get_settings().history_limit, after_id=summarized_upto),
        budget.history_tokens(estimate_tokens(turn_context)),
    )
    messages = build_messages(history, with_turn_context(turn_context, message), images)

    full_reply = ""
    try:
        for chunk in stream_reply(cfg["provider"], cfg["model"], system, messages, mode):
            full_reply += chunk
            yield sse(chunk)
    except ProviderError as e:
        yield sse(str(e), event="error")
        yield END_EVENT
        return  # error tidak disimpan ke riwayat
    except Exception as e:
        logger.exception("Error tak terduga saat streaming")
        yield sse(f"Terjadi error: {e}", event="error")
        yield END_EVENT
        return

    if full_reply:
        # Yang disimpan pesan mentah (tanpa <konteks>), supaya awalan prompt
        # giliran berikutnya identik dan bisa dibaca dari cache.
        memory.add_message(session_id, "user", message)
        memory.add_message(session_id, "assistant", full_reply)
        if auto_compact:
            compaction.maybe_compact_async(session_id, cfg["provider"], cfg["model"], context_tokens)
    yield END_EVENT
