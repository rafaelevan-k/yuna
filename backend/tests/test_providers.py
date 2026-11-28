import pytest

from app.services import settings_store as store
from app.services.llm import ProviderError, stream_reply

HELLO = [{"role": "user", "content": "halo"}]


def collect(provider, model):
    return "".join(stream_reply(provider, model, "sys", HELLO, "chat"))


@pytest.mark.parametrize("provider,msg", [
    ("anthropic", "API key Anthropic belum diisi"),
    ("deepseek", "API key DeepSeek belum diisi"),
    ("nope", "tidak dikenal"),
])
def test_missing_key_or_provider(provider, msg):
    with pytest.raises(ProviderError, match=msg):
        collect(provider, "m")


def test_unreachable_local_server_mentions_url():
    store.update_settings({"providers": {"custom": {"base_url": "http://127.0.0.1:9/v1"}}})
    with pytest.raises(ProviderError, match="127.0.0.1:9"):
        collect("custom", "any-model")


@pytest.mark.network
@pytest.mark.parametrize("provider,model,msg", [
    ("anthropic", "claude-opus-5-5", "API key Anthropic tidak valid"),
    ("openai", "gpt-5", "API key OpenAI tidak valid"),
    ("deepseek", "deepseek-flash", "API key DeepSeek tidak valid"),
])
def test_invalid_key_against_real_api(provider, model, msg):
    """Memanggil API asli dengan key palsu (hanya mengirim 'halo')."""
    store.update_settings({"providers": {provider: {"api_key": "sk-invalid-test-key-000"}}})
    with pytest.raises(ProviderError, match=msg):
        collect(provider, model)
