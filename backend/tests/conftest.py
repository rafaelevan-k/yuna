import os
import tempfile

import pytest

# Pastikan import app tidak pernah menyentuh data asli
os.environ["YUNA_DATA_DIR"] = tempfile.mkdtemp(prefix="yuna-test-")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402

GOOD_ORIGIN = "http://localhost:5173"
API_KEY_ENVS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY", "OPENROUTER_API_KEY",
                "GROQ_API_KEY", "GEMINI_API_KEY", "MISTRAL_API_KEY")


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Setiap test punya folder data sendiri dan tanpa API key dari env."""
    monkeypatch.setenv("YUNA_DATA_DIR", str(tmp_path / "data"))
    for k in API_KEY_ENVS:
        monkeypatch.delenv(k, raising=False)
    get_settings.cache_clear()
    get_settings().ensure_dirs()
    yield tmp_path / "data"
    get_settings.cache_clear()


@pytest.fixture
def client():
    return TestClient(app, headers={"Origin": GOOD_ORIGIN})


@pytest.fixture
def uploads(data_dir):
    d = data_dir / "uploads"

    def _add(name: str, content: bytes = b"hello") -> str:
        (d / name).write_bytes(content)
        return name

    return _add
