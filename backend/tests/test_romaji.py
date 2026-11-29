import httpx
import pytest

from app.services.tts import aivis
from app.services.tts.aivis import list_voices as real_list_voices  # conftest mematikan versi aslinya
from app.services.tts.romaji import to_romaji, voice_label


@pytest.mark.parametrize("kana,romaji", [
    ("まお", "mao"),
    ("コハク", "kohaku"),
    ("ふつー", "futsu"),
    ("せつなめ", "setsuname"),
    ("きゃりー", "kyari"),
    ("しょうこ", "shouko"),
    ("ちゃん", "chan"),
    ("まっちゃ", "matcha"),
    ("きって", "kitte"),
    ("ティア", "tia"),
    ("ファイ", "fai"),
    ("ジュン", "jun"),
])
def test_kana_to_romaji(kana, romaji):
    assert to_romaji(kana) == romaji


def test_non_kana_returns_none():
    assert to_romaji("上機嫌") is None
    assert to_romaji("Anneli") is None


@pytest.mark.parametrize("speaker,style,label", [
    ("まお", "からかい", "Mao – Jahil"),
    ("まお", "あまあま", "Mao – Manja"),
    ("コハク", "ねむたい", "Kohaku – Mengantuk"),
    ("コハク", "上機嫌", "Kohaku – Ceria"),
    ("まお", "ひそひそ", "Mao – Hisohiso"),  # gaya tak dikenal → romaji
    ("阿井田 茂", "謎", "阿井田 茂 – 謎"),  # kanji tak dikenal → tetap aslinya, tidak error
    ("Anneli", "ノーマル", "Anneli – Normal"),
])
def test_voice_label(speaker, style, label):
    assert voice_label(speaker, style) == label


def test_list_voices_keeps_style_ids_and_uses_latin_labels(monkeypatch):
    payload = [
        {"name": "まお", "styles": [{"name": "ノーマル", "id": 888753760, "type": "talk"},
                                    {"name": "からかい", "id": 888753764, "type": "talk"},
                                    {"name": "うた", "id": 1, "type": "sing"}]},
        {"name": "コハク", "styles": [{"name": "あまあま", "id": 1878365377, "type": "talk"}]},
    ]
    monkeypatch.setattr(aivis.httpx, "get", lambda url, timeout: httpx.Response(
        200, json=payload, request=httpx.Request("GET", url)))
    assert real_list_voices() == [
        ("888753760", "Mao – Normal"),
        ("888753764", "Mao – Jahil"),
        ("1878365377", "Kohaku – Manja"),
    ]
