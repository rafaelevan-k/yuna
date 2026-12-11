import pytest

from app.services import profile
from app.services.chat import learning
from app.services.chat.context import build_system_prompt
from app.services.chat.recall import handle_memory_command
from app.services.reminders import handle_reminder_command


@pytest.fixture
def fresh():
    """Pengguna baru: belum ada nama sama sekali."""
    profile._path().unlink(missing_ok=True)


def test_new_user_has_no_name_and_is_called_kak(client, fresh):
    body = client.get("/api/profile").json()
    assert body == {"name": "", "facts": [], "auto_learn": True, "city": "", "news_topic": ""}
    assert profile.who() == "Kak"
    assert "belum memberi tahu namanya" in build_system_prompt("chat")


def test_onboarding_sets_name_used_everywhere(client, fresh):
    r = client.patch("/api/profile", json={"name": "  Dimas   Pratama "})
    assert r.status_code == 200 and r.json()["name"] == "Dimas Pratama"
    prompt = build_system_prompt("chat")
    assert "asisten AI pribadi milik Dimas Pratama" in prompt
    assert "Revs" not in prompt and "{nama}" not in prompt
    assert handle_reminder_command("ingetin aku 10 menit lagi minum obat").startswith("Siap, Dimas Pratama!")


@pytest.mark.parametrize("bad", ["", "   ", "123", "a" * 31, "<script>", "Dimas!!"])
def test_name_validation(client, fresh, bad):
    assert client.patch("/api/profile", json={"name": bad}).status_code == 400
    assert profile.get_name() == ""


@pytest.mark.parametrize("ok", ["Revs", "Ayu", "D'Angelo", "Mary-Jane", "Budi S.", "Đức", "さくら"])
def test_name_accepts_real_names(ok):
    assert profile.clean_name(ok) == ok.rstrip(".")


def test_rename_by_chat():
    assert "Dimas" in handle_memory_command("panggil aku Dimas aja")
    assert profile.get_name() == "Dimas"
    assert "Sasa" in handle_memory_command("namaku Sasa")
    assert profile.get_name() == "Sasa"
    assert "Revs" in handle_memory_command("Yuna, panggil aku Revs.")
    assert profile.get_name() == "Revs"


def test_remember_list_forget():
    reply = handle_memory_command("ingat ya, aku alergi udang")
    assert reply == "Siap, aku ingat: Revs alergi udang."
    assert handle_memory_command("inget ya aku alergi udang").startswith("Itu sudah aku ingat")
    handle_memory_command("catat bahwa kucingku namanya Mochi")
    listed = handle_memory_command("apa saja yang kamu ingat tentang aku?")
    assert "Revs alergi udang" in listed and "kucingku namanya Mochi" in listed
    assert "Revs alergi udang" in build_system_prompt("chat")

    assert "alergi udang" in handle_memory_command("lupakan soal alergi udang")
    assert [f["text"] for f in profile.list_facts()] == ["kucingku namanya Mochi"]
    assert "nggak menemukan" in handle_memory_command("lupakan soal kopi")


@pytest.mark.parametrize(
    "message",
    [
        "ingatkan aku 10 menit lagi minum obat",  # pengingat, bukan memori
        "lupakan file itu",  # ganti topik
        "aku nggak ingat passwordku",
        "kamu ingat film yang bagus?",
        "halo yuna",
    ],
)
def test_not_memory_commands(message):
    assert handle_memory_command(message) is None


def test_memory_command_answered_without_model(client):
    r = client.post("/api/chat/stream", json={"message": "ingat ya aku suka kopi hitam", "session_id": "m1"})
    assert "Siap, aku ingat: Revs suka kopi hitam." in r.text


def test_facts_api(client):
    fact = client.post("/api/profile/facts", json={"text": "Revs suka hujan"}).json()
    assert fact["source"] == "manual"
    assert client.post("/api/profile/facts", json={"text": "revs suka hujan!"}).status_code == 409
    edited = client.put(f"/api/profile/facts/{fact['id']}", json={"text": "Revs suka gerimis"}).json()
    assert edited["text"] == "Revs suka gerimis"
    assert client.delete(f"/api/profile/facts/{fact['id']}").status_code == 204
    assert client.delete(f"/api/profile/facts/{fact['id']}").status_code == 404
    assert client.get("/api/profile").json()["facts"] == []
    assert client.patch("/api/profile", json={"auto_learn": False}).json()["auto_learn"] is False


@pytest.mark.parametrize(
    "message, expected",
    [
        ("aku kerja di bank sekarang", True),
        ("aku nggak suka pedas", True),
        ("kucingku namanya Mochi", True),
        ("ulang tahunku tanggal 3 Mei", True),
        ("berita terbaru hari ini?", False),
        ("buatkan fungsi sorting di python", False),
    ],
)
def test_worth_learning(message, expected):
    assert learning.worth_learning(message) is expected


def test_auto_learn_saves_new_facts(monkeypatch):
    seen = {}

    def fake_complete(provider, model, system, prompt, max_tokens=0):
        seen["prompt"] = prompt
        return 'Oke: ["Revs kerja di bank", "Revs kerja di bank", 42, "Revs suka kopi"]'

    monkeypatch.setattr(learning, "complete", fake_complete)
    profile.add_fact("Revs suka kopi", source="chat")
    saved = learning.learn("aku kerja di bank sekarang", "anthropic", "x")
    assert [f["text"] for f in saved] == ["Revs kerja di bank"]
    assert saved[0]["source"] == "auto"
    assert "Revs suka kopi" in seen["prompt"]  # yang sudah diingat ikut dikirim


def test_auto_learn_respects_switch(monkeypatch):
    calls = []
    monkeypatch.setattr(learning, "run_in_background", lambda fn: calls.append(fn))
    learning.maybe_learn_async("s", "aku kerja di bank", "anthropic", "x")
    assert len(calls) == 1
    learning._pending.clear()
    profile.set_auto_learn(False)
    learning.maybe_learn_async("s2", "aku kerja di bank", "anthropic", "x")
    assert len(calls) == 1


def test_parse_facts_garbage():
    assert learning.parse_facts("tidak ada") == []
    assert learning.parse_facts("[not json") == []
    assert learning.parse_facts("[]") == []


def test_name_is_dropped_from_commands():
    profile.set_name("Dimas")
    from app.services.system_actions import extract_open_target

    assert extract_open_target("buka notepad, Dimas") == "notepad"
    assert handle_reminder_command("ingetin minum obat 10 menit lagi Dimas").count('"minum obat"') == 1
