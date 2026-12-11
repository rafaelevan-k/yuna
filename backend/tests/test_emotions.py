"""Tag emosi [happy] dkk. dibuang dari jawaban dan dikirim sebagai event terpisah."""
import json

import pytest

from app.services.chat.emotions import EmotionFilter, strip_tags


def run(chunks):
    f = EmotionFilter()
    parts = [p for c in chunks for p in f.feed(c)] + f.flush()
    text = "".join(v for k, v in parts if k == "text")
    return text, [v for k, v in parts if k == "emotion"]


def test_leading_tag_removed_and_reported():
    text, emos = run(["[happy] Halo Revs!"])
    assert text == "Halo Revs!"
    assert emos == [{"emotion": "happy", "at": 0}]


def test_tag_split_across_chunks():
    text, emos = run(["[ha", "ppy]", " Halo", "! [s", "ad] Tapi maaf."])
    assert text == "Halo! Tapi maaf."
    assert [e["emotion"] for e in emos] == ["happy", "sad"]
    assert emos[1]["at"] == len("Halo! ")


@pytest.mark.parametrize("chunks", [["Lihat [1] dan [catatan]."], ["array[", "0] = x"], ["harga [h", "ari ini]"]])
def test_other_brackets_untouched(chunks):
    text, emos = run(chunks)
    assert text == "".join(chunks)
    assert emos == []


def test_unfinished_tag_at_end_is_kept_as_text():
    text, _ = run(["Selesai [hap"])
    assert text == "Selesai [hap"


def test_case_insensitive_and_strip_tags():
    text, emos = run(["[Surprised]Wah!"])
    assert (text, emos[0]["emotion"]) == ("Wah!", "surprised")
    assert strip_tags("[happy] Halo [sad] maaf") == "Halo maaf"


def test_stream_sends_emotion_events_and_saves_clean_reply(client, monkeypatch):
    from app.services.chat import orchestrator

    monkeypatch.setattr(
        orchestrator, "stream_reply", lambda *a, **k: iter(["[hap", "py] Halo", " juga! [sad", "] Tapi", " aku capek."])
    )
    res = client.post("/api/chat/stream", json={"message": "halo yuna", "mode": "chat", "session_id": "emo"})
    body = res.text
    events = [b for b in body.split("\n\n") if b.startswith("event: emotion")]
    assert [json.loads(e.split("data: ", 1)[1])["emotion"] for e in events] == ["happy", "sad"]
    assert "[happy]" not in body and "[sad" not in body
    from app.services import memory

    assert memory.get_history("emo")[-1]["content"] == "Halo juga! Tapi aku capek."


def test_system_prompt_asks_for_tags():
    from app.services.chat.context import build_system_prompt

    assert "[happy]" in build_system_prompt("chat")
