"""Konteks per pesan hanya berisi file / kode yang relevan dengan pesan itu, dan hanya dari sesi ini."""
import pytest

from app.services import memory
from app.services.chat import orchestrator
from app.services.chat.intents import is_followup, is_small_talk
from app.services.rag import index_project, retrieve
from app.services.rag import indexer

CV = b"Pengalaman: asisten dosen basis data 2024. Skill: Laravel, Vue, PostgreSQL."
JADWAL = b"Senin: CRM 08.00. Rabu: Basis Data 10.00. Jumat: Statistika 13.00."


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(provider, model, system, messages, mode, **kw):
        seen.append({"system": system, "last": messages[-1]["content"]})
        yield "oke"

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    return seen


def run(message, sid="s1", attachment=None, mode="chat"):
    return "".join(orchestrator.chat_stream(message, mode, sid, attachment=attachment))


def konteks(call) -> str:
    return call["last"].split("</konteks>")[0]


# ------------------------------------------------------------------ deteksi
@pytest.mark.parametrize("text", ["halo yuna, lagi apa?", "makasih yuna!", "wkwkwk", "pagi revs", "apa kabar?"])
def test_small_talk_detected(text):
    assert is_small_talk(text)


@pytest.mark.parametrize("text", ["kenapa query ini lambat?", "ringkas file CV aku", "rabu ada kuliah apa?"])
def test_real_questions_are_not_small_talk(text):
    assert not is_small_talk(text)


def test_followup_needs_reference_or_shared_words():
    # Bentuk yang sama dengan files.load_for_prompt: nama file ikut dicocokkan
    text = f"=== ISI FILE YANG DIMINTA (jadwal_kuliah.txt) ===\n{JADWAL.decode()}"
    assert is_followup("terus poin keduanya gimana?", text)       # menunjuk balik
    assert is_followup("hari rabu ada kuliah apa?", text)           # kata pentingnya ada di file
    assert not is_followup("rekomendasi film horor dong", text)     # topik lain
    assert not is_followup("makasih yuna!", text)                   # sapaan
    assert not is_followup("oke, ganti topik", text)


# ------------------------------------------------------------------ lampiran lama tidak diungkit
def test_greeting_after_old_attachment_has_no_file_context(calls, uploads):
    uploads("CV_Revs.txt", CV)
    run("tolong cek CV aku", attachment="CV_Revs.txt")
    run("halo yuna, lagi apa?")

    greeting = konteks(calls[-1])
    assert "asisten dosen" not in greeting
    assert "CV_Revs" not in greeting  # nama file pun tidak disebut
    assert "Jangan mengungkit file" in calls[-1]["system"]


def test_unrelated_question_does_not_pull_recent_file(calls, uploads):
    uploads("jadwal_kuliah.txt", JADWAL)
    run("ringkas ya", attachment="jadwal_kuliah.txt")
    run("rekomendasi film horor dong")
    assert "Basis Data" not in konteks(calls[-1])


def test_question_about_the_file_still_pulls_it(calls, uploads):
    uploads("jadwal_kuliah.txt", JADWAL)
    run("ringkas ya", attachment="jadwal_kuliah.txt")
    run("makasih yuna!")                      # sapaan tidak membawa isi file...
    assert "Basis Data" not in konteks(calls[-1])
    run("hari rabu ada kuliah apa?")          # ...tapi pertanyaan lanjutan tentang isinya tetap
    assert "Basis Data" in konteks(calls[-1])


def test_file_asked_later_in_same_session_by_reference(calls, uploads):
    uploads("jadwal_kuliah.txt", JADWAL)
    run("simpan ya", attachment="jadwal_kuliah.txt")
    for _ in range(orchestrator.FILE_FOLLOWUP_TURNS + 1):
        run("rekomendasi film horor dong")    # lewat jendela tindak lanjut
    run("jelaskan isi file tadi")             # "file tadi" → lampiran terbaru sesi ini
    assert "Basis Data" in konteks(calls[-1])


def test_session_file_list_only_when_message_mentions_files(calls, uploads):
    uploads("jadwal_kuliah.txt", JADWAL)
    run("simpan ya", attachment="jadwal_kuliah.txt")
    run("oke, ganti topik")
    run("siapa penemu lampu?")
    assert "jadwal_kuliah" not in konteks(calls[-1])
    run("lampiran yang kemarin aku kirim namanya apa?")
    assert "- jadwal_kuliah.txt" in konteks(calls[-1])


# ------------------------------------------------------------------ cakupan sesi
def test_attachment_from_another_session_is_not_used(calls, uploads):
    uploads("CV_Revs.txt", CV)
    run("tolong cek CV aku", sid="lama", attachment="CV_Revs.txt")

    run("jelaskan isi file ini", sid="baru")
    ctx = konteks(calls[-1])
    assert "asisten dosen" not in ctx and "CV_Revs" not in ctx


def test_file_named_explicitly_is_still_read_from_any_session(calls, uploads):
    uploads("laporan_keuangan.pdf")
    uploads("catatan_rapat.txt", b"ISI-RAPAT")
    run("ringkas catatan_rapat.txt", sid="baru")
    assert "ISI-RAPAT" in konteks(calls[-1])


def test_session_attachments_are_scoped_and_ordered():
    memory.add_message("a", "user", "x", attachment="satu.txt")
    memory.add_message("a", "user", "y", attachment="dua.txt")
    memory.add_message("a", "user", "z", attachment="satu.txt")
    memory.add_message("b", "user", "w", attachment="lain.txt")
    assert memory.session_attachments("a") == ["dua.txt", "satu.txt"]  # yang terakhir dipakai di akhir
    assert memory.session_attachments("c") == []


# ------------------------------------------------------------------ mode coding
@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    lines = [f"def helper_{i}():\n    return {i}" for i in range(40)]
    lines.insert(20, "def hitung_diskon(harga):\n    return harga * 0.9")
    (root / "toko.py").write_text("\n".join(lines), encoding="utf-8")
    (root / "README.md").write_text("# Yuna\nAsisten pribadi Yuna.", encoding="utf-8")
    index_project(root)
    return str(root)


def test_coding_greeting_skips_code_retrieval(calls, project):
    memory.set_session_project("c1", project)
    run("halo yuna", sid="c1", mode="coding")
    assert "Potongan kode" not in konteks(calls[-1])
    run("fungsi hitung_diskon itu gimana?", sid="c1", mode="coding")
    assert "hitung_diskon" in konteks(calls[-1])


def test_retrieve_drops_overlapping_chunks(project, monkeypatch):
    hits = retrieve("hitung_diskon harga", project, k=5)
    assert hits
    for i, a in enumerate(hits):
        for b in hits[i + 1:]:
            assert not (a["path"] == b["path"] and a["start"] <= b["end"] and b["start"] <= a["end"])
    assert indexer.OVERLAP_LINES > 0  # tumpang tindih memang ada di index
