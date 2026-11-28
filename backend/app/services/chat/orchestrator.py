"""
Alur utama satu pesan chat, dikirim ke frontend sebagai Server-Sent Events.

1. Perintah buka app/path  → dijalankan langsung tanpa LLM
2. "file apa saja?"        → dijawab langsung
3. Selain itu              → susun system prompt + riwayat → stream dari LLM
"""
import logging
from typing import Iterator

from app.core.config import get_settings
from app.services import memory
from app.services.chat.context import build_system_prompt
from app.services.chat.intents import detect_file_intent
from app.services.files import list_uploaded_files, load_for_prompt
from app.services.llm import ProviderError, stream_reply
from app.services.settings_store import get_mode_config
from app.services.system_actions import handle_open_command

logger = logging.getLogger(__name__)

END_EVENT = "event: end\ndata: [DONE]\n\n"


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


def _direct_reply(session_id: str, message: str, reply: str) -> Iterator[str]:
    memory.add_message(session_id, "user", message)
    memory.add_message(session_id, "assistant", reply)
    yield sse(reply)
    yield END_EVENT


def chat_stream(message: str, mode: str, session_id: str) -> Iterator[str]:
    yield ": connected\n\n"

    # 1️⃣ Perintah buka app / path
    result = handle_open_command(message)
    if result is not None:
        yield from _direct_reply(session_id, message, result)
        return

    # 2️⃣ File
    file_context, images = "", []
    intent = detect_file_intent(message)
    if intent and intent.kind == "list":
        files = list_uploaded_files()
        reply = ("File yang sudah diupload:\n" + "\n".join(f"- {f}" for f in files)) if files \
            else "Belum ada file yang diupload, Revs."
        yield from _direct_reply(session_id, message, reply)
        return
    if intent and intent.kind == "file":
        try:
            file_context, images = load_for_prompt(intent.filename)
        except Exception as e:
            file_context = f"(Gagal membaca file {intent.filename}: {e})\n"

    # 3️⃣ LLM
    system = build_system_prompt(mode, message, file_context)
    history = memory.get_history(session_id, limit=get_settings().history_limit)
    messages = build_messages(history, message, images)
    cfg = get_mode_config(mode)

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
        memory.add_message(session_id, "user", message)
        memory.add_message(session_id, "assistant", full_reply)
    yield END_EVENT
