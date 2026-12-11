"""
Adapter LLM: Anthropic (Claude) dan semua API berformat OpenAI
(OpenAI, DeepSeek, Groq, OpenRouter, Ollama, dll — lihat presets.py).

Format pesan internal (netral):
    system: str
    messages: [{"role": "user"|"assistant", "content": str, "images": [Image]?}]
    Image = {"media_type": "image/png", "data": "<base64>"}

stream_reply(...) menghasilkan potongan teks. Error dilempar sebagai
ProviderError dengan pesan yang ramah untuk ditampilkan ke user.

Caching: system prompt dibuat stabil oleh pemanggil dan konteks per giliran
ada di pesan user terakhir, jadi awalan (system + riwayat) bisa dibaca dari
cache. Anthropic memakai breakpoint eksplisit; OpenAI/DeepSeek meng-cache
awalan yang sama secara otomatis.
"""
import logging
from typing import Generator, Iterable

from app.core.config import get_settings
from app.services.profile import who
from app.services.settings_store import SettingsError, get_provider_config

logger = logging.getLogger("yuna.usage")

CACHE = {"type": "ephemeral"}


class ProviderError(Exception):
    pass


def _retry_hint(error) -> str:
    """'Coba lagi dalam 20 detik.' dari header retry-after, kalau ada."""
    try:
        seconds = int(float(error.response.headers.get("retry-after")))
        return f" Coba lagi dalam {seconds} detik."
    except (AttributeError, TypeError, ValueError):
        return " Coba lagi sebentar lagi."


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
    for i, m in enumerate(messages):
        blocks = [
            {"type": "image", "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}
            for img in (m.get("images") or [])
            if m["role"] == "user"
        ]
        text = {"type": "text", "text": m["content"]}
        # Breakpoint cache di pesan riwayat terakhir (sebelum pesan baru): awalan
        # sampai titik ini akan sama persis di giliran berikutnya.
        if i == len(messages) - 2:
            text["cache_control"] = CACHE
        blocks.append(text)
        out.append({"role": m["role"], "content": blocks})
    return out


def _log_anthropic_usage(model: str, usage) -> None:
    if usage is None:
        return
    logger.info(
        "%s input=%s cache_read=%s cache_write=%s output=%s",
        model,
        usage.input_tokens,
        getattr(usage, "cache_read_input_tokens", 0) or 0,
        getattr(usage, "cache_creation_input_tokens", 0) or 0,
        usage.output_tokens,
    )


def _stream_anthropic(
    cfg: dict, model: str, system: str, messages: list[dict], mode: str, usage: dict
) -> Iterable[str]:
    import anthropic

    if not cfg["api_key"]:
        raise ProviderError(f"API key Anthropic belum diisi. Buka ⚙️ Pengaturan dulu ya, {who()}.")

    client_kwargs = dict(api_key=cfg["api_key"], timeout=get_settings().request_timeout_s)
    if cfg["base_url"]:
        client_kwargs["base_url"] = cfg["base_url"]  # mis. proxy / gateway
    client = anthropic.Anthropic(**client_kwargs)
    params = dict(
        model=model,
        max_tokens=64000 if mode == "coding" else 16000,
        # System stabil → breakpoint cache pertama
        system=[{"type": "text", "text": system, "cache_control": CACHE}],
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
        _log_anthropic_usage(model, final.usage)
        if final.usage:
            u = final.usage
            usage["input"] = (
                u.input_tokens + (getattr(u, "cache_read_input_tokens", 0) or 0)
                + (getattr(u, "cache_creation_input_tokens", 0) or 0)
            )
            usage["output"] = u.output_tokens
        if final.stop_reason == "refusal":
            yield f"\n\n_(Maaf {who()}, permintaan ini ditolak oleh model.)_"
        elif final.stop_reason == "max_tokens":
            yield "\n\n_(Jawaban terpotong karena batas panjang.)_"
    except anthropic.AuthenticationError:
        raise ProviderError("API key Anthropic tidak valid.")
    except anthropic.PermissionDeniedError:
        raise ProviderError("API key Anthropic tidak punya akses ke model ini.")
    except anthropic.NotFoundError:
        raise ProviderError(f"Model Anthropic '{model}' tidak ditemukan.")
    except anthropic.RateLimitError as e:
        raise ProviderError("Kena rate limit Anthropic." + _retry_hint(e))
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


def _log_openai_usage(model: str, usage) -> None:
    details = getattr(usage, "prompt_tokens_details", None)
    cached = getattr(details, "cached_tokens", None)
    if cached is None:  # DeepSeek melaporkan cache dengan nama field sendiri
        cached = (getattr(usage, "model_extra", None) or {}).get("prompt_cache_hit_tokens", 0)
    reasoning = getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None) or 0
    logger.info(
        "%s input=%s cache_read=%s output=%s (reasoning=%s)",
        model, usage.prompt_tokens, cached or 0, usage.completion_tokens, reasoning,
    )


def _stream_openai_compatible(
    cfg: dict, model: str, system: str, messages: list[dict], mode: str, usage: dict
) -> Iterable[str]:
    """OpenAI dan semua layanan yang meniru API-nya (DeepSeek, Groq, Ollama, dll)."""
    import openai

    name = cfg["label"]
    if cfg["needs_key"] and not cfg["api_key"]:
        raise ProviderError(f"API key {name} belum diisi. Buka ⚙️ Pengaturan dulu ya, {who()}.")
    if not cfg["base_url"]:
        raise ProviderError(f"Base URL untuk {name} belum diisi.")

    client = openai.OpenAI(
        api_key=cfg["api_key"] or "not-needed",  # server lokal tidak butuh key
        base_url=cfg["base_url"],
        timeout=get_settings().request_timeout_s,
    )
    params = dict(model=model, messages=_openai_messages(system, messages), stream=True)
    if cfg.get("stream_usage"):
        params["stream_options"] = {"include_usage": True}
    if extra := (cfg.get("extra_body") or {}).get(mode):
        params["extra_body"] = extra  # parameter khusus provider, mis. thinking DeepSeek
    try:
        stream = client.chat.completions.create(**params)
        for chunk in stream:
            if chunk.usage:
                _log_openai_usage(model, chunk.usage)
                usage["input"] = chunk.usage.prompt_tokens
                usage["output"] = chunk.usage.completion_tokens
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
    except openai.RateLimitError as e:
        raise ProviderError(f"Kena rate limit / kuota {name} habis." + _retry_hint(e))
    except openai.BadRequestError as e:
        hint = " Model ini mungkin tidak mendukung gambar." if any(m.get("images") for m in messages) else ""
        raise ProviderError(f"Request ke {name} ditolak: {e.message}.{hint}")
    except openai.APIStatusError as e:
        raise ProviderError(f"Server {name} error ({e.status_code}). Coba lagi nanti.")
    except openai.APIConnectionError:
        raise ProviderError(f"Tidak bisa terhubung ke {name} ({cfg['base_url']}). Cek koneksi / pastikan server-nya jalan.")


# ======================================================================
def stream_reply(
    provider: str, model: str, system: str, messages: list[dict], mode: str, usage: dict | None = None
) -> Generator[str, None, None]:
    """usage (opsional) diisi {'input', 'output'} dari provider setelah stream selesai."""
    usage = usage if usage is not None else {}
    try:
        cfg = get_provider_config(provider)
    except SettingsError as e:
        raise ProviderError(str(e))

    if cfg["kind"] == "anthropic":
        yield from _stream_anthropic(cfg, model, system, messages, mode, usage)
    elif cfg["kind"] == "openai_compatible":
        yield from _stream_openai_compatible(cfg, model, system, messages, mode, usage)
    else:
        raise ProviderError(f"Jenis provider '{cfg['kind']}' tidak didukung.")


# ======================================================================
# Panggilan non-streaming (dipakai auto compact)
# ======================================================================
def complete(provider: str, model: str, system: str, prompt: str, max_tokens: int = 4000) -> str:
    """Satu jawaban utuh (tanpa streaming). Error dilempar sebagai ProviderError."""
    try:
        cfg = get_provider_config(provider)
    except SettingsError as e:
        raise ProviderError(str(e))
    if cfg["needs_key"] and not cfg["api_key"]:
        raise ProviderError(f"API key {cfg['label']} belum diisi.")
    timeout = get_settings().request_timeout_s

    if cfg["kind"] == "anthropic":
        import anthropic

        client = anthropic.Anthropic(api_key=cfg["api_key"], base_url=cfg["base_url"] or None, timeout=timeout)
        try:
            msg = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "low"},  # merangkum tidak butuh mikir dalam
            )
        except anthropic.APIError as e:
            raise ProviderError(f"Gagal memanggil Anthropic: {e}") from e
        _log_anthropic_usage(f"{model} (compact)", msg.usage)
        if msg.stop_reason == "refusal":
            raise ProviderError("Model menolak membuat ringkasan.")
        return "".join(b.text for b in msg.content if b.type == "text").strip()

    import openai

    client = openai.OpenAI(api_key=cfg["api_key"] or "not-needed", base_url=cfg["base_url"], timeout=timeout)
    try:
        res = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            # Tugas ringan (ringkasan, judul): pakai pengaturan mode chat, mis. tanpa thinking DeepSeek
            **({"extra_body": extra} if (extra := (cfg.get("extra_body") or {}).get("chat")) else {}),
        )
    except openai.APIError as e:
        raise ProviderError(f"Gagal memanggil {cfg['label']}: {e}") from e
    if res.usage:
        _log_openai_usage(f"{model} (compact)", res.usage)
    return (res.choices[0].message.content or "").strip()
