"""
Adapter LLM: Anthropic (Claude) dan semua API berformat OpenAI
(OpenAI, DeepSeek, Groq, OpenRouter, Ollama, dll — lihat presets.py).

Format pesan internal (netral):
    system: str
    messages: [{"role": "user"|"assistant", "content": str, "images": [Image]?}]
    Image = {"media_type": "image/png", "data": "<base64>"}

stream_reply(...) menghasilkan potongan teks. Error dilempar sebagai
ProviderError dengan pesan yang ramah untuk ditampilkan ke user.
"""
from typing import Generator, Iterable

from app.core.config import get_settings
from app.services.settings_store import SettingsError, get_provider_config




class ProviderError(Exception):
    pass


# ======================================================================
# ANTHROPIC
# ======================================================================
# Model yang mendukung server-side refusal fallback (fallbacks="default").
ANTHROPIC_FALLBACK_MODELS = {
    "claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5",
    "claude-opus-5", "claude-sonnet-5-5",
}


def _anthropic_messages(messages: list[dict]) -> list[dict]:
    out = []
    for m in messages:
        images = m.get("images") or []
        if images and m["role"] == "user":
            content = [
                {"type": "image", "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}
                for img in images
            ]
            content.append({"type": "text", "text": m["content"]})
        else:
            content = m["content"]
        out.append({"role": m["role"], "content": content})
    return out


def _stream_anthropic(cfg: dict, model: str, system: str, messages: list[dict], mode: str) -> Iterable[str]:
    import anthropic

    if not cfg["api_key"]:
        raise ProviderError("API key Anthropic belum diisi. Buka ⚙️ Pengaturan dulu ya, Revs.")

    client_kwargs = dict(api_key=cfg["api_key"], timeout=get_settings().request_timeout_s)
    if cfg["base_url"]:
        client_kwargs["base_url"] = cfg["base_url"]  # mis. proxy / gateway
    client = anthropic.Anthropic(**client_kwargs)
    params = dict(
        model=model,
        max_tokens=64000 if mode == "coding" else 16000,
        system=system,
        messages=_anthropic_messages(messages),
        # Chat santai cukup effort rendah; coding butuh mikir lebih dalam.
        output_config={"effort": "high" if mode == "coding" else "low"},
    )
    if model in ANTHROPIC_FALLBACK_MODELS:
        # Kalau model menolak (refusal), API otomatis mencoba model cadangan.
        params["betas"] = ["server-side-fallback-2026-07-01"]
        params["fallbacks"] = "default"

    try:
        with client.beta.messages.stream(**params) as stream:
            for text in stream.text_stream:
                yield text
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            yield "\n\n_(Maaf Revs, permintaan ini ditolak oleh model.)_"
        elif final.stop_reason == "max_tokens":
            yield "\n\n_(Jawaban terpotong karena batas panjang.)_"
    except anthropic.AuthenticationError:
        raise ProviderError("API key Anthropic tidak valid.")
    except anthropic.PermissionDeniedError:
        raise ProviderError("API key Anthropic tidak punya akses ke model ini.")
    except anthropic.NotFoundError:
        raise ProviderError(f"Model Anthropic '{model}' tidak ditemukan.")
    except anthropic.RateLimitError:
        raise ProviderError("Kena rate limit Anthropic. Coba lagi sebentar lagi.")
    except anthropic.BadRequestError as e:
        raise ProviderError(f"Request ke Anthropic ditolak: {e.message}")
    except anthropic.APIStatusError as e:
        raise ProviderError(f"Server Anthropic error ({e.status_code}). Coba lagi nanti.")
    except anthropic.APIConnectionError:
        raise ProviderError("Tidak bisa terhubung ke Anthropic. Cek koneksi internet.")


# ======================================================================
# OPENAI
# ======================================================================
def _openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out = [{"role": "system", "content": system}]
    for m in messages:
        images = m.get("images") or []
        if images and m["role"] == "user":
            content = [{"type": "text", "text": m["content"]}] + [
                {"type": "image_url", "image_url": {"url": f"data:{img['media_type']};base64,{img['data']}"}}
                for img in images
            ]
        else:
            content = m["content"]
        out.append({"role": m["role"], "content": content})
    return out


def _stream_openai_compatible(cfg: dict, model: str, system: str, messages: list[dict], mode: str) -> Iterable[str]:
    """OpenAI dan semua layanan yang meniru API-nya (DeepSeek, Groq, Ollama, dll)."""
    import openai

    name = cfg["label"]
    if cfg["needs_key"] and not cfg["api_key"]:
        raise ProviderError(f"API key {name} belum diisi. Buka ⚙️ Pengaturan dulu ya, Revs.")
    if not cfg["base_url"]:
        raise ProviderError(f"Base URL untuk {name} belum diisi.")

    client = openai.OpenAI(
        api_key=cfg["api_key"] or "not-needed",  # server lokal tidak butuh key
        base_url=cfg["base_url"],
        timeout=get_settings().request_timeout_s,
    )
    try:
        stream = client.chat.completions.create(
            model=model,
            messages=_openai_messages(system, messages),
            stream=True,
        )
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
    except openai.AuthenticationError:
        raise ProviderError(f"API key {name} tidak valid.")
    except openai.PermissionDeniedError:
        raise ProviderError(f"API key {name} tidak punya akses ke model ini.")
    except openai.NotFoundError:
        raise ProviderError(f"Model '{model}' tidak ditemukan di {name} (atau Base URL salah).")
    except openai.RateLimitError:
        raise ProviderError(f"Kena rate limit / kuota {name} habis. Coba lagi nanti.")
    except openai.BadRequestError as e:
        hint = " Model ini mungkin tidak mendukung gambar." if any(m.get("images") for m in messages) else ""
        raise ProviderError(f"Request ke {name} ditolak: {e.message}.{hint}")
    except openai.APIStatusError as e:
        raise ProviderError(f"Server {name} error ({e.status_code}). Coba lagi nanti.")
    except openai.APIConnectionError:
        raise ProviderError(f"Tidak bisa terhubung ke {name} ({cfg['base_url']}). Cek koneksi / pastikan server-nya jalan.")


# ======================================================================
def stream_reply(provider: str, model: str, system: str, messages: list[dict], mode: str) -> Generator[str, None, None]:
    try:
        cfg = get_provider_config(provider)
    except SettingsError as e:
        raise ProviderError(str(e))

    if cfg["kind"] == "anthropic":
        yield from _stream_anthropic(cfg, model, system, messages, mode)
    elif cfg["kind"] == "openai_compatible":
        yield from _stream_openai_compatible(cfg, model, system, messages, mode)
    else:
        raise ProviderError(f"Jenis provider '{cfg['kind']}' tidak didukung.")
