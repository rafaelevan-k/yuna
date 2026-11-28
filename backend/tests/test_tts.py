import asyncio

import pytest

from app.services import tts
from app.services.tts import edge


@pytest.fixture
def fake_edge(monkeypatch):
    """Edge TTS palsu: mengalirkan 3 potongan 'MP3'."""
    calls = []

    async def fake_stream(text, voice):
        calls.append((text, voice))
        for part in (b"ID3", b"-audio-", b"-end"):
            yield part

    monkeypatch.setattr(edge, "stream", fake_stream)
    return calls


def test_clean_text_removes_markdown_code_and_urls():
    text = "# Judul\n**Halo** Revs! Cek [docs](https://x.dev) ya.\n```python\nprint(1)\n```\n- poin `satu`"
    assert tts.clean_text_for_tts(text) == "Judul Halo Revs! Cek docs ya. poin satu"


def test_audio_streams_first_then_comes_from_cache(client, fake_edge, data_dir):
    client.post("/api/settings", json={"tts": {"voice": "id-ID-ArdiNeural"}})

    url = client.post("/api/tts", json={"text": "Halo **Revs**"}).json()["audio_url"]
    assert url.startswith("/api/tts/stream/")

    r = client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert r.content == b"ID3-audio--end"
    assert fake_edge == [("Halo Revs", "id-ID-ArdiNeural")]

    # Permintaan berikutnya untuk teks yang sama dilayani dari file cache
    again = client.post("/api/tts", json={"text": "Halo Revs"}).json()["audio_url"]
    assert again == url
    assert client.get(again).content == b"ID3-audio--end"
    assert len(fake_edge) == 1  # Edge TTS tidak dipanggil lagi
    assert len(list((data_dir / "tts").glob("*.mp3"))) == 1
    assert not list((data_dir / "tts").glob("*.part"))


def test_interrupted_stream_is_not_cached(client, monkeypatch, data_dir):
    async def broken(text, voice):
        yield b"ID3"
        raise RuntimeError("koneksi putus")

    monkeypatch.setattr(edge, "stream", broken)
    url = client.post("/api/tts", json={"text": "halo"}).json()["audio_url"]
    with pytest.raises(RuntimeError):
        client.get(url)
    assert list((data_dir / "tts").iterdir()) == []  # tidak ada file setengah jadi
    # Bisa dicoba lagi: job masih ada dan tidak ada file cache rusak
    assert client.post("/api/tts", json={"text": "halo"}).json()["audio_url"] == url


def test_unknown_stream_id(client):
    assert client.get("/api/tts/stream/" + "0" * 32).status_code == 404
    assert client.get("/api/tts/stream/bukan-id").status_code == 422


def test_empty_text_rejected(client):
    assert client.post("/api/tts", json={"text": "```code only```"}).status_code == 400


def test_old_audio_files_are_cleaned(fake_edge, data_dir):
    for i in range(tts.KEEP_FILES + 5):
        asyncio.run(tts.synthesize(f"halo {i}", "edge", "id-ID-GadisNeural"))
    assert len(list((data_dir / "tts").iterdir())) == tts.KEEP_FILES


def test_same_text_is_served_from_cache(fake_edge):
    a = asyncio.run(tts.synthesize("Halo **Revs**", "edge", "id-ID-GadisNeural"))
    b = asyncio.run(tts.synthesize("Halo Revs", "edge", "id-ID-GadisNeural"))  # teks bersihnya sama
    c = asyncio.run(tts.synthesize("Halo Revs", "edge", "id-ID-ArdiNeural"))  # suara beda
    assert a == b != c
    assert len(fake_edge) == 2


@pytest.mark.network
def test_edge_tts_real(data_dir):
    name = asyncio.run(tts.synthesize("Halo Revs, aku Yuna.", "edge", "id-ID-GadisNeural"))
    assert (data_dir / "tts" / name).stat().st_size > 1000
