"""
Daftar provider LLM yang didukung Yuna.

kind:
- "anthropic"          → SDK Anthropic (Claude)
- "openai_compatible"  → SDK OpenAI + base_url. Dipakai OpenAI sendiri dan
                         semua layanan yang meniru API OpenAI (DeepSeek, Groq, dll).

Base URL dan context_tokens di sini adalah default; user bisa menggantinya di pengaturan.
context_tokens dibuat konservatif untuk provider yang modelnya bervariasi (agregator/lokal).
Tambah provider baru cukup dengan menambah entri di PRESETS.
"""

PRESETS: dict[str, dict] = {
    "anthropic": {
        "label": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-opus-5-5",
        "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"],
        "context_tokens": 1_000_000,
        "needs_key": True,
        "env_key": "ANTHROPIC_API_KEY",
    },
    "openai": {
        "label": "OpenAI",
        "kind": "openai_compatible",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-5",
        "models": ["gpt-5", "gpt-5-mini"],
        "context_tokens": 128_000,
        "stream_usage": True,  # kirim stream_options.include_usage
        "needs_key": True,
        "env_key": "OPENAI_API_KEY",
    },
    "deepseek": {
        "label": "DeepSeek",
        "kind": "openai_compatible",
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-flash",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
        "context_tokens": 1_000_000,
        "stream_usage": True,  # kirim stream_options.include_usage
        # DeepSeek "berpikir" secara default dan token pikirannya ditagih sebagai output.
        # Untuk ngobrol santai tidak perlu; mode coding tetap berpikir.
        "extra_body": {"chat": {"thinking": {"type": "disabled"}}},
        "needs_key": True,
        "env_key": "DEEPSEEK_API_KEY",
    },
    "openrouter": {
        "label": "OpenRouter",
        "kind": "openai_compatible",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "",
        "models": [],
        "context_tokens": 128_000,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": True,
        "env_key": "OPENROUTER_API_KEY",
    },
    "groq": {
        "label": "Groq",
        "kind": "openai_compatible",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "",
        "models": [],
        "context_tokens": 32_000,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": True,
        "env_key": "GROQ_API_KEY",
    },
    "gemini": {
        "label": "Google Gemini (OpenAI-compat)",
        "kind": "openai_compatible",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "default_model": "",
        "models": [],
        "context_tokens": 1_000_000,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": True,
        "env_key": "GEMINI_API_KEY",
    },
    "mistral": {
        "label": "Mistral",
        "kind": "openai_compatible",
        "base_url": "https://api.mistral.ai/v1",
        "default_model": "",
        "models": [],
        "context_tokens": 128_000,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": True,
        "env_key": "MISTRAL_API_KEY",
    },
    "ollama": {
        "label": "Ollama (lokal)",
        "kind": "openai_compatible",
        "base_url": "http://localhost:11434/v1",
        "default_model": "llama3:8b",
        "models": ["llama3:8b", "dolphin-llama3"],
        "context_tokens": 8_192,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": False,
        "env_key": "",
    },
    "lmstudio": {
        "label": "LM Studio (lokal)",
        "kind": "openai_compatible",
        "base_url": "http://localhost:1234/v1",
        "default_model": "",
        "models": [],
        "context_tokens": 8_192,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": False,
        "env_key": "",
    },
    "custom": {
        "label": "Custom (OpenAI-compatible)",
        "kind": "openai_compatible",
        "base_url": "",  # wajib diisi user
        "default_model": "",
        "models": [],
        "context_tokens": 32_000,
        "stream_usage": False,  # kirim stream_options.include_usage
        "needs_key": False,  # tergantung layanan; key opsional
        "env_key": "",
    },
}
