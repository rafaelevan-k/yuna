from ai_core.llm import coding_llm
from ai_core.memory import save_chat
from rag.retriever import retrieve_context_bundle
import json
import requests
from config.settings import SYSTEM_PROMPT_CHAT
from ai_core.system_context import build_system_context
from ai_core.web_search import web_search

print("Revs Personal AI Assistant (local)")
mode = input("Mode (chat/coding): ").lower()
print("ketik 'exit' untuk keluar\n")

if mode == "coding":
    llm = coding_llm
    ai_name = "Yuna (code)"
else:
    llm = None
    ai_name = "Yuna (chat)"

print(f"{ai_name} siap membantu ✨\n")


def is_technical_question(text: str) -> bool:
    keywords = [
        "controller", "model", "route", "api",
        "fungsi", "method", "class", "error",
        "bug"
    ]
    text = text.lower()
    return any(k in text for k in keywords)


def needs_web_search(text: str) -> bool:
    keywords = [
        "siapa", "developer", "developed by",
        "apa itu", "game", "rilis",
        "perusahaan", "studio",
        "kapan", "tahun", "versi", "update"
    ]
    text = text.lower()
    return any(k in text for k in keywords)


while True:
    user_input = input("You: ")

    if user_input.lower() == "exit":
        print("Anda keluar dari program Yuna. Sampai jumpa!")
        break

    system_context = build_system_context()
    prompt = user_input  # default fallback

    # ================= CHAT MODE =================
    if mode == "chat":
        web_context = ""

        if needs_web_search(user_input):
            results = web_search(user_input)

            if not results:
                print(
                    f"{ai_name}: Maaf, saya tidak menemukan sumber web yang dapat dipercaya untuk menjawab pertanyaan ini."
                )
                continue  # ⬅️ stop di sini, balik ke input

            web_context = "\n".join(
                f"- {r['title']}: {r['snippet']} (source: {r['url']})"
                for r in results
            )

        prompt = f"""<s>[INST] <<SYS>>
{SYSTEM_PROMPT_CHAT}

SYSTEM CONTEXT:
{system_context}

CRITICAL RULES:
- Use WEB FACTS if provided.
- Do NOT guess.
- Do NOT invent facts.
<</SYS>>

WEB FACTS:
{web_context}

USER MESSAGE:
{user_input} [/INST]
"""

    # ================= CODING MODE (RAG) =================
    elif mode == "coding" and is_technical_question(user_input):
        context_blocks = retrieve_context_bundle(user_input)

        formatted_context = ""
        if context_blocks:
            print("\n🔍 ===== CONTEXT DIAMBIL =====")
            for c in context_blocks:
                print(f"\n📄 File: {c['path']}")
                print(c["content"][:400])
            print("\n🔍 ==========================\n")

            formatted_context = "\n\n".join(
                f"FILE: {c['path']}\n{c['content']}"
                for c in context_blocks
            )

        prompt = f"""
You are Yuna (code), Revs Personal AI Assistant.

{system_context}

Rules:
- Answer ONLY using the provided project context.
- Always mention the file name.
- If not found, say:
  "Based on the indexed project, I cannot find evidence of this."

PROJECT CONTEXT:
{formatted_context}

USER QUESTION:
{user_input}
"""

    # ================= EXECUTION =================
    if mode == "chat":
        payload = {
            "model": "llama3:8b",
            "prompt": prompt,
            "stream": False
        }

        try:
            res = requests.post("http://localhost:11434/api/generate", json=payload)
            res.raise_for_status()
            response = res.json().get("response", "")
        except requests.exceptions.HTTPError:
            if res.status_code == 404:
                response = "[Error: Model 'llama3:8b' tidak ditemukan. Silakan jalankan 'ollama pull llama3:8b' di terminal]"
            else:
                response = f"[Error: HTTPException {res.status_code}]"
        except requests.exceptions.ConnectionError:
            response = "[Error: Tidak dapat terhubung ke Ollama. Pastikan aplikasi Ollama sudah berjalan.]"
        except Exception as e:
            response = f"[Error: {str(e)}]"
    else:
        response = llm.invoke(prompt)

    print(f"{ai_name}:", response)

    save_chat(
        user=user_input,
        ai=response,
        ai_name=ai_name,
        mode=mode
    )
