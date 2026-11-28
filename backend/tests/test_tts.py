import pytest

from app.services import tts


def test_clean_text_removes_markdown_code_and_urls():
    text = "# Judul\n**Halo** Revs! Cek [docs](https://x.dev) ya.\n```python\nprint(1)\n```\n- poin `satu`"
    assert tts.clean_text_for_tts(text) == "Judul Halo Revs! Cek docs ya. poin satu"


def test_tts_endpoint_uses_selected_engine(client, monkeypatch, data_dir):
    async def fake_edge(text, voice, output):
        assert voice == "id-ID-ArdiNeural"
        output.write_bytes(b"ID3")

    from app.services.tts import edge
    monkeypatch.setattr(edge, "synthesize", fake_edge)
    client.post("/api/settings", json={"tts": {"voice": "id-ID-ArdiNeural"}})

    r = client.post("/api/tts", json={"text": "Halo **Revs**"})
    assert r.status_code == 200
    url = r.json()["audio_url"]
    assert url.startswith("/media/tts/") and url.endswith(".mp3")
    assert (data_dir / "tts" / url.rsplit("/", 1)[1]).exists()


def test_old_audio_files_are_cleaned(monkeypatch, data_dir):
    import asyncio

    from app.services.tts import edge

    async def fake_edge(text, voice, output):
        output.write_bytes(b"ID3")

    monkeypatch.setattr(edge, "synthesize", fake_edge)
    for i in range(tts.KEEP_FILES + 5):
        asyncio.run(tts.synthesize(f"halo {i}", "edge", "id-ID-GadisNeural"))
    assert len(list((data_dir / "tts").iterdir())) == tts.KEEP_FILES


def test_empty_text_rejected():
    import asyncio

    with pytest.raises(tts.TTSError):
        asyncio.run(tts.synthesize("```code only```", "edge", "id-ID-GadisNeural"))


@pytest.mark.network
def test_edge_tts_real(data_dir):
    import asyncio

    name = asyncio.run(tts.synthesize("Halo Revs, aku Yuna.", "edge", "id-ID-GadisNeural"))
    assert (data_dir / "tts" / name).stat().st_size > 1000


def test_same_text_is_served_from_cache(monkeypatch, data_dir):
    import asyncio

    from app.services.tts import edge

    calls = []

    async def fake_edge(text, voice, output):
        calls.append(text)
        output.write_bytes(b"ID3")

    monkeypatch.setattr(edge, "synthesize", fake_edge)
    a = asyncio.run(tts.synthesize("Halo **Revs**", "edge", "id-ID-GadisNeural"))
    b = asyncio.run(tts.synthesize("Halo Revs", "edge", "id-ID-GadisNeural"))  # teks bersihnya sama
    c = asyncio.run(tts.synthesize("Halo Revs", "edge", "id-ID-ArdiNeural"))  # suara beda
    assert a == b != c
    assert len(calls) == 2
