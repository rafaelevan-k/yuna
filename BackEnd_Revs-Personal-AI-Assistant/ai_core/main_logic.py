from typing import Generator
import re
import json
import requests
from ai_core.system_context import build_system_context
from ai_core.session_memory import add_message, get_context
from ai_core.tools.executor import open_path
from ai_core.tools.dispatcher import dispatch_tool
from ai_core.tools.file_reader import list_uploaded_files, read_file
from ai_core.web_search import web_search
from config.settings import SYSTEM_PROMPT_CHAT, CODING_PROMPT


# ================= SIMPLE INTENT DETECTOR =================
def extract_open_target(text: str) -> str | None:
    """
    Detect natural open commands:
    - buka notepad
    - open chrome
    - jalankan D:\\Folder
    """
    # Hanya kalau kalimat DIAWALI kata perintah, supaya "aku lagi open-minded"
    # atau "cara run laravel?" tidak dianggap perintah.
    match = re.match(
        r"^\s*(?:yuna[,\s]+)?(?:tolong\s+)?(buka|bukain|open|jalankan|run)\s+(.+)$",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if match:
        return match.group(2).strip()
    return None


# ================= FILE TOOL INTENT =================
def extract_file_intent(text: str) -> dict | None:
    """
    Detect file-related intent:
    - baca file laporan.pdf
    - jelaskan isi file ini
    - ringkas file data.csv
    - file apa saja yang sudah diupload
    """
    t = text.lower()

    if "file apa" in t or "daftar file" in t:
        return {
            "tool_call": {
                "name": "list_files"
            }
        }

    match = re.search(r"\b(file|dokumen)\b\s+(.+)", t)
    if match:
        filename = match.group(2).strip().rstrip("?.!")
        return {
            "tool_call": {
                "name": "read_file",
                "args": {
                    "filename": filename
                }
            }
        }
    
    # NEW: Handle "bacakan file ini" or "apa isi filenya"
    if any(k in t for k in ["bacakan", "apa isi", "jelaskan isi", "ringkas"]):
        files = list_uploaded_files()
        if files:
            # Pick the latest uploaded file
            return {
                "tool_call": {
                    "name": "read_file",
                    "args": {
                        "filename": files[-1]
                    }
                }
            }

    return None


# ================= WEB SEARCH DETECTOR =================
def needs_web_search(text: str) -> bool:
    """
    Detect if user message needs web search:
    - siapa, apa, kapan, dimana
    - berita terbaru, info terkini
    """
    keywords = [
        "siapa", "apa itu", "kapan", "dimana", "bagaimana cara",
        "developer", "developed by", "rilis", "tahun", "versi", "update",
        "berita", "terbaru", "hari ini", "sekarang", "cuaca", "harga",
        "skor", "pertandingan", "film", "lagu", "artis", "tokoh",
        "kenapa", "mengapa", "apa yang terjadi"
    ]
    text = text.lower()
    return any(k in text for k in keywords)


# ================= MAIN STREAM =================
def yuna_stream(
    message: str,
    mode: str,
    session_id: str
) -> Generator[str, None, None]:

    # SSE handshake (WAJIB)
    yield ": connected\n\n"

    # ======================================================
    # 1️⃣ PRIORITAS TOOL: OPEN APP / PATH (NO LLM)
    # ======================================================
    target = extract_open_target(message)

    result = open_path(target) if target else None
    if result is not None:
        add_message(session_id, "user", message)
        yield f"data: {result}\n\n"
        yield "event: end\ndata: [DONE]\n\n"
        add_message(session_id, "assistant", result)
        return

    # ======================================================
    # 2️⃣ PRIORITAS TOOL: FILE (READ / LIST)
    # ======================================================
    intent = extract_file_intent(message)
    file_context = ""
    if intent:
        tool_res = dispatch_tool(intent["tool_call"])
        # Jika itu isi file, kita masukkan ke konteks chat, bukan langsung di-yield
        if intent["tool_call"]["name"] == "read_file" and "tidak ditemukan" not in tool_res:
            file_context = f"\n\nISI FILE YANG DIMINTA ({intent['tool_call']['args'].get('filename')}):\n{tool_res}\n"
        else:
            # Jika cuma list_files atau error, yield langsung
            yield f"data: {tool_res}\n\n"
            yield "event: end\ndata: [DONE]\n\n"
            add_message(session_id, "assistant", tool_res)
            return

    # ======================================================
    # 3️⃣ NORMAL CHAT (LLM)
    # ======================================================
    system_context = build_system_context()
    if file_context:
        system_context += file_context
    history = get_context(session_id)

    import base64
    import os

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    upload_dir = os.path.join(base_dir, "api", "uploads")
    images_b64 = []
    file_contents = []

    if os.path.exists(upload_dir):
        for filename in os.listdir(upload_dir):
            filepath = os.path.join(upload_dir, filename)
            if not os.path.isfile(filepath):
                continue
                
            ext = filename.lower().split(".")[-1]
            if ext in ["png", "jpg", "jpeg", "webp"]:
                try:
                    with open(filepath, "rb") as f:
                        images_b64.append(base64.b64encode(f.read()).decode("utf-8"))
                except Exception:
                    pass
            elif ext in ["txt", "md", "csv", "json", "js", "py", "html", "css", "vue", "pdf"]:
                try:
                    content = read_file(filename)
                    if content:
                        file_contents.append(f"Isi file {filename}:\n{content}")
                except Exception:
                    pass

    if file_contents:
        system_context += "\n\n=== DOKUMEN YANG TELAH DIUPLOAD ===\n" 
        system_context += "\n\n".join(file_contents)

    history_text = "\n".join(
        f"{m['role']}: {m['content']}" for m in history
    )

    web_context = ""
    if mode == "chat" and needs_web_search(message):
        results = web_search(message)
        if results:
            web_context = "\n=== HASIL SEARCH WEB ===\n"
            web_context += "\n".join(
                f"- {r['title']}: {r['snippet']} (Source: {r['url']})"
                for r in results
            )

    system_prompt = CODING_PROMPT if mode == "coding" else SYSTEM_PROMPT_CHAT
    
    # FORMAT PERSONA-LOCK (Agar tidak dongo)
    prompt = f"""[INST] <<SYS>>
{system_prompt}
<</SYS>>

CONTEXT: {system_context}

USER MESSAGE: {message} [/INST]
Tentu Rev, as your Yuna: """

    add_message(session_id, "user", message)

    current_model = "dolphin-llama3"

    payload = {
        "model": current_model,
        "prompt": prompt,
        "stream": True,
        "options": {
            "temperature": 1.0,    # Meningkatkan kreativitas dan keberanian respon
            "top_p": 0.95,         # Memberikan variasi kata yang lebih luas
            "repeat_penalty": 1.0, # Membuat kalimat terasa lebih natural/mengalir
            "num_predict": 500     # Memastikan respon tetap padat tapi lengkap
        }
    } 

    if images_b64:
        payload["images"] = images_b64

    full_reply = ""
    response = None
    try:
        response = requests.post("http://localhost:11434/api/generate", json=payload, stream=True)
        response.raise_for_status()

        for line in response.iter_lines():
            if line:
                data = json.loads(line.decode("utf-8"))
                chunk = data.get("response", "")
                if chunk:
                    full_reply += chunk
                    chunk_str = chunk.replace('\n', '\ndata: ')
                    yield f"data: {chunk_str}\n\n"
    except requests.exceptions.HTTPError:
        if response is not None and response.status_code == 404:
            error_msg = f"[Error: Model '{current_model}' tidak ditemukan di Ollama. Silakan jalankan 'ollama pull {current_model}' di terminal]"
        else:
            status_code = response.status_code if response is not None else "Unknown"
            error_msg = f"[Error: HTTPException {status_code}]"
        yield f"data: {error_msg}\n\n"
        full_reply += error_msg
    except requests.exceptions.ConnectionError:
        error_msg = "[Error: Tidak dapat terhubung ke Ollama. Pastikan aplikasi Ollama sudah berjalan.]"
        yield f"data: {error_msg}\n\n"
        full_reply += error_msg
    except Exception as e:
        error_msg = f"[Error: {str(e)}]"
        yield f"data: {error_msg}\n\n"
        full_reply += error_msg

    add_message(session_id, "assistant", full_reply)
    yield "event: end\ndata: [DONE]\n\n"
