"""
Alur utama satu pesan chat, dikirim ke frontend sebagai Server-Sent Events.

1. Perintah buka app/path  → dijalankan langsung tanpa LLM
2. "file apa saja?"        → dijawab langsung
3. Selain itu              → system prompt stabil + riwayat (dipangkas sesuai
                             anggaran token) + pesan user yang diberi <konteks>
                             → stream dari LLM
"""
import json
import logging
import threading
import time
from typing import Iterator

from app.core.config import get_settings
from app.services import memory, screen
from app.services.chat import compaction, titles
from app.services.chat.budget import Budget, estimate_tokens, fit_history, output_reserve
from app.services.chat.context import build_system_prompt, build_turn_context, with_turn_context
from app.services.chat.intents import changes_topic, detect_file_intent, is_followup, is_small_talk
from app.services.files import file_exists, list_uploaded_files, load_for_prompt
from app.services.llm import ProviderError, stream_reply
from app.services.settings_store import SettingsError, get_model_config, get_provider_config, is_auto_compact
from app.services.chat import learning
from app.services.chat.emotions import EmotionFilter
from app.services.chat.recall import handle_memory_command
from app.services.profile import who
from app.services.system_actions import handle_command

logger = logging.getLogger(__name__)

END_EVENT = "event: end\ndata: [DONE]\n\n"

# File yang sedang dibahas boleh ikut dikirim untuk beberapa pesan berikutnya, tapi hanya
# kalau pesan itu masih membahasnya (lihat intents.is_followup)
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


def _requested_file(
    session_id: str, message: str, attachment: str | None = None, session_files: list[str] | None = None
) -> tuple[str, list[dict]] | None:
    """Isi file untuk pesan ini: yang dilampirkan / disebut di pesan ini, atau file yang baru saja
    dibahas di sesi ini KALAU pesan ini memang masih membahasnya (bukan sapaan / topik lain)."""
    intent = None if attachment else detect_file_intent(message, session_files)
    if attachment:
        name = attachment
    elif intent and intent.kind == "file":
        name = intent.filename
    elif (active := _active_files.get(session_id)) and active["remaining"] > 0:
        active["remaining"] -= 1
        if changes_topic(message):
            _active_files.pop(session_id, None)
            return None
        if is_small_talk(message):
            return None  # "makasih" / "halo" tidak perlu isi file, tapi file masih bisa dibahas lagi
        loaded = _load(active["filename"])
        file_text = loaded[0] if not loaded[1] else ""  # gambar: hanya kata penunjuk yang dipakai
        return loaded if is_followup(message, file_text) else None
    else:
        _active_files.pop(session_id, None)
        return None
    _active_files[session_id] = {"filename": name, "remaining": FILE_FOLLOWUP_TURNS}
    return _load(name)


def _load(name: str) -> tuple[str, list[dict]]:
    try:
        return load_for_prompt(name)
    except Exception as e:
        return f"(Gagal membaca file {name}: {e})\n", []


# ------------------------------------------------------------------ alur
def _direct_reply(session_id: str, mode: str, message: str, reply: str) -> Iterator[str]:
    memory.add_message(session_id, "user", message)
    memory.add_message(session_id, "assistant", reply)
    memory.touch_session(session_id, mode, message)
    yield sse(reply)
    if spoken := getattr(reply, "spoken", None):
        # Yuna Desktop mengucapkan ini, bukan seluruh teksnya (mis. ringkasan draf email)
        yield sse(json.dumps(spoken), event="spoken")
    yield END_EVENT


# ------------------------------------------------------------------ pemakaian konteks
def _context_after_reply(session_id, usage, system, messages, reply, context_tokens) -> dict:
    """Token konteks percakapan setelah jawaban ini (angka asli provider kalau ada)."""
    if usage.get("input"):
        used = usage["input"] + usage.get("output", 0)
        memory.set_context_used(session_id, used)
        return {"used": used, "limit": context_tokens, "estimated": False}
    used = estimate_tokens(system) + sum(estimate_tokens(m["content"]) for m in messages) + estimate_tokens(reply)
    memory.set_context_used(session_id, None)
    return {"used": used, "limit": context_tokens, "estimated": True}


def context_usage(session_id: str, mode: str) -> dict:
    """Pemakaian konteks sesi untuk UI: angka terakhir dari provider, atau perkiraan."""
    cfg = get_model_config()
    try:
        context_tokens = get_provider_config(cfg["provider"])["context_tokens"]
    except SettingsError:
        context_tokens = 32_000
    stored = memory.get_context_used(session_id)
    if stored:
        return {"used": stored, "limit": context_tokens, "estimated": False}

    summary, upto = memory.get_summary(session_id) if is_auto_compact() else ("", 0)
    history = fit_history(
        memory.get_history(session_id, limit=get_settings().history_limit, after_id=upto),
        get_settings().history_token_budget,
    )
    if not history and not summary:
        # Belum ada percakapan: konteks belum terpakai (system prompt baru dikirim bersama pesan pertama)
        return {"used": 0, "limit": context_tokens, "estimated": False}
    used = estimate_tokens(build_system_prompt(mode, summary)) + sum(estimate_tokens(m["content"]) for m in history)
    return {"used": used, "limit": context_tokens, "estimated": True}


def chat_stream(message: str, mode: str, session_id: str, attachment: str | None = None) -> Iterator[str]:
    yield ": connected\n\n"
    if not _try_claim(session_id):
        yield sse("Yuna masih menjawab pesan sebelumnya di sesi ini. Tunggu sebentar ya.", event="error")
        yield END_EVENT
        return
    try:
        yield from _chat(message, mode, session_id, attachment)
    finally:
        _release(session_id)


def _chat(message: str, mode: str, session_id: str, attachment: str | None = None) -> Iterator[str]:
    if attachment and not file_exists(attachment):
        yield sse(f"File '{attachment}' tidak ditemukan. Coba upload ulang.", event="error")
        yield END_EVENT
        return

    # "Yuna, lihat layarku" → screenshot dilampirkan seperti gambar yang diupload
    if not attachment and screen.wants_screen(message):
        try:
            attachment = screen.capture()
        except screen.ScreenError as e:
            yield sse(str(e), event="error")
            yield END_EVENT
            return
        yield sse(json.dumps({"attachment": attachment}), event="attachment")

    # 1️⃣ Perintah memori ("panggil aku …", "ingat ya …"), buka app / path / putar lagu (pesan dengan lampiran selalu membahas file-nya)
    result = None if attachment else (handle_memory_command(message) or handle_command(message, session_id))
    if result is not None:
        yield from _direct_reply(session_id, mode, message, result)
        return

    # 2️⃣ Daftar file
    session_files = [f for f in memory.session_attachments(session_id) if file_exists(f)]
    intent = None if attachment else detect_file_intent(message, session_files)
    if intent and intent.kind == "list":
        files = list_uploaded_files()
        reply = ("File yang sudah diupload:\n" + "\n".join(f"- {f}" for f in files)) if files \
            else f"Belum ada file yang diupload, {who()}."
        yield from _direct_reply(session_id, mode, message, reply)
        return

    # 3️⃣ LLM
    cfg = get_model_config()
    try:
        provider = get_provider_config(cfg["provider"])
        kind, context_tokens = provider["kind"], provider["context_tokens"]
    except SettingsError:
        kind, context_tokens = "openai_compatible", 32_000  # stream_reply akan melaporkan errornya

    file_context, images = _requested_file(session_id, message, attachment, session_files) or ("", [])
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
    project_root = memory.get_session_project(session_id) if mode == "coding" else None
    turn_context = build_turn_context(
        mode, message, file_context, budget.turn_context_tokens, project_root, session_files
    )
    history = fit_history(
        memory.get_history(session_id, limit=get_settings().history_limit, after_id=summarized_upto),
        budget.history_tokens(estimate_tokens(turn_context)),
    )
    messages = build_messages(history, with_turn_context(turn_context, message), images)

    full_reply = ""
    usage: dict = {}
    tags = EmotionFilter()  # [happy] dkk. dibuang dari teks, dikirim sebagai event "emotion"

    def emit(parts):
        nonlocal full_reply
        for kind, value in parts:
            if kind == "emotion":
                yield sse(json.dumps(value), event="emotion")
            else:
                full_reply += value
                yield sse(value)

    try:
        for chunk in stream_reply(cfg["provider"], cfg["model"], system, messages, mode, usage=usage):
            yield from emit(tags.feed(chunk))
        yield from emit(tags.flush())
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
        memory.add_message(session_id, "user", message, attachment=attachment)
        memory.add_message(session_id, "assistant", full_reply)
        memory.touch_session(session_id, mode, message)
        yield sse(json.dumps(_context_after_reply(session_id, usage, system, messages, full_reply, context_tokens)),
                  event="usage")
        titles.maybe_title_async(session_id, cfg["provider"], cfg["model"])
        learning.maybe_learn_async(session_id, message, cfg["provider"], cfg["model"])
        if auto_compact:
            compaction.maybe_compact_async(session_id, cfg["provider"], cfg["model"], context_tokens)
    yield END_EVENT
