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


# ------------------------------------------------------------------ AivisSpeech (Jepang)
@pytest.fixture
def fake_aivis(monkeypatch):
    """AivisSpeech palsu yang 'berjalan', plus penerjemah palsu."""
    from app.services.tts import aivis, translate

    calls = {"translate": [], "synth": []}
    monkeypatch.setattr(aivis, "is_running", lambda: True)
    monkeypatch.setattr(aivis, "list_voices", lambda timeout=3.0: [("888", "Anneli – ノーマル"), ("889", "Anneli – 上機嫌")])
    monkeypatch.setattr(translate, "to_japanese", lambda text: calls["translate"].append(text) or "こんにちは、レブス！")

    def synth(text, voice, output):
        calls["synth"].append((text, voice))
        output.write_bytes(b"RIFF-wav")

    monkeypatch.setattr(aivis, "synthesize", synth)
    return calls


def test_aivis_speaks_japanese_translation(client, fake_aivis, data_dir):
    r = client.post("/api/settings", json={"tts": {"engine": "aivis", "voice": "889"}})
    assert r.status_code == 200, r.text

    res = client.post("/api/tts", json={"text": "Halo **Revs**!"}).json()
    assert res["engine"] == "aivis"
    audio = client.get(res["audio_url"])
    assert audio.headers["content-type"] == "audio/wav" and audio.content == b"RIFF-wav"
    assert fake_aivis["translate"] == ["Halo Revs!"]  # teks bersih yang diterjemahkan
    assert fake_aivis["synth"] == [("こんにちは、レブス！", "889")]

    # Diputar ulang → dari cache, tanpa terjemah / sintesis lagi
    again = client.post("/api/tts", json={"text": "Halo Revs!"}).json()
    assert client.get(again["audio_url"]).content == b"RIFF-wav"
    assert len(fake_aivis["translate"]) == 1 and len(fake_aivis["synth"]) == 1


def test_aivis_offline_falls_back_to_edge(client, fake_edge, monkeypatch):
    from app.services.tts import aivis

    client.post("/api/settings", json={"tts": {"engine": "aivis"}})
    monkeypatch.setattr(aivis, "is_running", lambda: False)
    res = client.post("/api/tts", json={"text": "halo"}).json()
    assert res["engine"] == "edge"
    assert client.get(res["audio_url"]).content == b"ID3-audio--end"
    assert fake_edge == [("halo", "id-ID-GadisNeural")]


def test_aivis_voices_listed_in_settings(client, fake_aivis):
    engines = client.get("/api/settings").json()["tts_engines"]
    assert engines["aivis"]["available"] is True
    assert engines["aivis"]["voices"] == ["888", "889"]
    assert engines["aivis"]["voice_labels"]["889"] == "Anneli – 上機嫌"
    client.post("/api/settings", json={"tts": {"engine": "aivis"}})
    assert client.post("/api/settings", json={"tts": {"voice": "bukan-angka"}}).status_code == 400


def test_aivis_unavailable_in_settings(client, monkeypatch):
    from app.services.tts import aivis

    monkeypatch.setattr(aivis, "list_voices", lambda timeout=3.0: None)
    engine = client.get("/api/settings").json()["tts_engines"]["aivis"]
    assert engine["available"] is False and engine["voices"] == []


# ------------------------------------------------------------------ AivisSpeech per kalimat
def test_split_japanese_sentences():
    text = "こんにちは、レブス！今日はいい天気だね。散歩しよう？うん。"
    assert tts.split_sentences(text, min_chars=6) == ["こんにちは、レブス！", "今日はいい天気だね。", "散歩しよう？うん。"]
    # kalimat sangat panjang dipotong di 、
    long = "あ" * 100 + "、" + "い" * 100 + "。"
    parts = tts.split_sentences(long, max_chars=140)
    assert "".join(parts) == long and all(len(p) <= 140 for p in parts)


def test_aivis_parts_play_sentence_by_sentence(client, fake_aivis, monkeypatch, data_dir):
    from app.services.tts import translate

    monkeypatch.setattr(
        translate, "to_japanese", lambda text: fake_aivis["translate"].append(text) or "こんにちは、レブス！元気にしてた？今日はとってもいい天気だね。"
    )
    client.post("/api/settings", json={"tts": {"engine": "aivis", "voice": "889"}})

    res = client.post("/api/tts", json={"text": "Halo Revs! Cuacanya bagus ya.", "parts": True}).json()
    assert res["engine"] == "aivis"
    assert len(res["audio_urls"]) == 2 and res["audio_url"] == res["audio_urls"][0]
    assert res["weights"] == [len("こんにちは、レブス！元気にしてた？"), len("今日はとってもいい天気だね。")]
    for url in res["audio_urls"]:
        audio = client.get(url)
        assert audio.status_code == 200 and audio.content == b"RIFF-wav"
    # dibuat berurutan, per kalimat
    assert fake_aivis["synth"] == [("こんにちは、レブス！元気にしてた？", "889"), ("今日はとってもいい天気だね。", "889")]

    # Diputar ulang → terjemahan & audio dari cache
    again = client.post("/api/tts", json={"text": "Halo Revs! Cuacanya bagus ya.", "parts": True}).json()
    assert again["audio_urls"] == res["audio_urls"]
    assert [client.get(u).content for u in again["audio_urls"]] == [b"RIFF-wav", b"RIFF-wav"]
    assert len(fake_aivis["translate"]) == 1 and len(fake_aivis["synth"]) == 2
    assert not list((data_dir / "tts").glob("*.part"))


def test_aivis_part_failure_is_reported(client, fake_aivis, monkeypatch):
    from app.services.tts import aivis

    def broken(text, voice, output):
        raise aivis.AivisError("AivisSpeech mati")

    monkeypatch.setattr(aivis, "synthesize", broken)
    client.post("/api/settings", json={"tts": {"engine": "aivis"}})
    res = client.post("/api/tts", json={"text": "halo", "parts": True}).json()
    r = client.get(res["audio_url"])
    assert r.status_code == 500 and "AivisSpeech mati" in r.json()["detail"]


def test_parts_with_edge_is_a_single_part(client, fake_edge):
    res = client.post("/api/tts", json={"text": "halo", "parts": True}).json()
    assert res["engine"] == "edge" and res["audio_urls"] == [res["audio_url"]]
    assert client.get(res["audio_url"]).content == b"ID3-audio--end"
