"""Briefing pagi: cuaca (Open-Meteo), jadwal (pengingat hari ini), berita, dirangkai model atau templat."""
from datetime import datetime, timedelta

import httpx
import pytest

from app.services import briefing, profile
from app.services.llm import ProviderError
from app.services.reminders import store


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


GEO = {"results": [{"name": "Bandung", "latitude": -6.9, "longitude": 107.6}]}
FORECAST = {
    "current": {"temperature_2m": 22.4, "weather_code": 3},
    "daily": {
        "temperature_2m_max": [27.6], "temperature_2m_min": [18.2],
        "precipitation_probability_max": [80], "weather_code": [63],
    },
}


@pytest.fixture
def online(monkeypatch):
    calls = []

    def get(url, params=None, timeout=None):
        calls.append((url, params))
        return FakeResponse(GEO if "geocoding" in url else FORECAST)

    monkeypatch.setattr(briefing.httpx, "get", get)
    monkeypatch.setattr(briefing, "news", lambda topic="": [{"title": "Timnas menang 2-0 atas Vietnam", "source": "X"}])
    briefing._geo_cache.clear()
    return calls


@pytest.fixture
def no_model(monkeypatch):
    def fail(*a, **k):
        raise ProviderError("API key belum diisi.")

    monkeypatch.setattr(briefing, "complete", fail)


def test_weather_from_open_meteo(online):
    w = briefing.weather("bandung")
    assert w == {"city": "Bandung", "now": 22, "low": 18, "high": 28, "rain": 80, "sky": "hujan"}
    assert online[0][1]["name"] == "bandung"
    briefing.weather("Bandung")
    assert sum("geocoding" in url for url, _ in online) == 1  # koordinat kota disimpan


def test_weather_skipped_without_city_or_when_offline(monkeypatch):
    assert briefing.weather("") is None

    def down(*a, **k):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(briefing.httpx, "get", down)
    briefing._geo_cache.clear()
    assert briefing.weather("Jakarta") is None


def test_todays_reminders_only():
    now = datetime.now().astimezone().replace(hour=8, minute=0, second=0, microsecond=0)
    store.add_reminder("meeting tim", now + timedelta(hours=2))
    store.add_reminder("bayar listrik", now + timedelta(days=1))
    store.add_reminder("sudah lewat", now - timedelta(hours=1))
    assert briefing.todays_schedule(now) == [{"text": "meeting tim", "time": "jam 10.00"}]


def test_template_when_no_model(online, no_model, client):
    profile.set_briefing(city="Bandung")
    data = client.get("/api/briefing").json()
    text = data["text"]
    assert text.startswith(("Selamat pagi, Revs!", "Selamat siang, Revs!", "Selamat sore, Revs!", "Selamat malam, Revs!"))
    assert "Bandung" in text and "payung" in text and "Timnas menang 2-0" in text
    assert data["weather"]["city"] == "Bandung"


def test_model_writes_the_briefing(online, monkeypatch):
    seen = {}

    def fake_complete(provider, model, system, prompt, max_tokens):
        seen["prompt"] = prompt
        return "Pagi, Revs! Hari ini hujan, bawa payung ya."

    monkeypatch.setattr(briefing, "complete", fake_complete)
    profile.set_briefing(city="Bandung")
    assert briefing.build()["text"] == "Pagi, Revs! Hari ini hujan, bawa payung ya."
    assert "Bandung" in seen["prompt"] and "Timnas" in seen["prompt"]


@pytest.mark.parametrize(
    "message, hit",
    [
        ("briefing pagi dong", True),
        ("Yuna, briefing", True),
        ("bacain rangkuman hari ini", True),
        ("apa itu briefing yang bagus untuk presentasi?", False),
        ("buat briefing untuk tim marketing", False),
    ],
)
def test_briefing_command(message, hit):
    assert briefing.is_briefing_command(message) is hit


def test_briefing_command_answers_in_chat(online, no_model, client):
    res = client.post("/api/chat/stream", json={"message": "briefing pagi dong", "mode": "chat", "session_id": "b1"})
    assert "Timnas menang 2-0" in res.text


def test_profile_city_and_topic(client):
    r = client.patch("/api/profile", json={"city": "  Surabaya ", "news_topic": "teknologi"})
    assert r.json()["city"] == "Surabaya" and r.json()["news_topic"] == "teknologi"
    assert client.patch("/api/profile", json={"city": "<script>"}).status_code == 400
    assert client.patch("/api/profile", json={"city": "x" * 61}).status_code == 400


def test_news_skips_index_pages(monkeypatch):
    class FakeDDGS:
        def __init__(self, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def news(self, query, **k):
            return [
                {"title": "Berita Gaya Hidup Terkini - Tren Fashion", "source": "A"},
                {"title": "INDEKS BERITA", "source": "A"},
                {"title": "Kumpulan Berita Keuangan Terbaru Dan Terkini Indonesia", "source": "A"},
                {"title": "Harga beras turun di Jawa Timur", "source": "B"},
                {"title": "Harga beras turun di Jawa Timur", "source": "C"},
                {"title": "KRL tambah jadwal malam", "source": "D"},
            ]

    import ddgs

    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)
    assert [n["title"] for n in briefing.news()] == ["Harga beras turun di Jawa Timur", "KRL tambah jadwal malam"]
