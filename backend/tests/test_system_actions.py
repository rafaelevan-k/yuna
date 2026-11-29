import pytest

from app.services import system_actions
from app.services.system_actions import (
    TargetKind,
    apps,
    classify_target,
    extract_open_target,
    folders,
    handle_open_command,
)


@pytest.fixture
def launched(monkeypatch):
    """Aplikasi tidak benar-benar dibuka saat test; yang 'dibuka' dicatat di sini."""
    opened = []
    monkeypatch.setattr(apps, "resolve", lambda key: f"C:/fake/{key}.exe")
    monkeypatch.setattr(apps, "_launch", opened.append)
    monkeypatch.setattr(system_actions.os, "startfile", opened.append, raising=False)
    return opened


@pytest.mark.parametrize("text,expected", [
    ("aku lagi open minded nih", None),
    ("gimana cara run laravel?", None),
    ("kapan buka puasa?", None),
    ("buka notepad", "notepad"),
    ("Yuna, tolong buka chrome", "chrome"),
    ("buka notepad yuna", "notepad"),
    ("bukain notepad dong", "notepad"),
    ("tolong bukakan aplikasi VS Code ya", "VS Code"),
    ("Yuna bisa buka spotify sekarang?", "spotify"),
    ("open notepad please", "notepad"),
    ("jalanin kalkulator dulu dong!", "kalkulator"),
    ("buka folder D:\\Kuliah Semester 1 ya", "D:\\Kuliah Semester 1"),
])
def test_open_command_must_start_message(text, expected):
    assert extract_open_target(text) == expected


@pytest.mark.parametrize("name,key", [
    ("notepad", "notepad"), ("Notepad", "notepad"), ("notepadnya", "notepad"),
    ("vs code", "vscode"), ("Visual Studio Code", "vscode"), ("google chrome", "chrome"),
    ("file explorer", "explorer"), ("microsoft word", "word"), ("wa", "whatsapp"),
    ("calc", "calculator"), ("task manager", "taskmgr"), ("regedit", None), ("puasa", None),
])
def test_app_aliases(name, key):
    assert apps.find_app(name) == key


def test_classify_targets(tmp_path):
    exe = tmp_path / "x.exe"
    exe.write_bytes(b"MZ")
    doc = tmp_path / "x.pdf"
    doc.write_bytes(b"%PDF")

    assert classify_target("notepad") == (TargetKind.APP, "notepad")
    assert classify_target("VS Code") == (TargetKind.APP, "vscode")
    assert classify_target("regedit")[0] is TargetKind.NONE       # bukan whitelist
    assert classify_target("file laporan.pdf")[0] is TargetKind.NONE
    assert classify_target(str(exe))[0] is TargetKind.DENIED      # file eksekusi
    assert classify_target(str(doc))[0] is TargetKind.PATH
    assert classify_target(str(tmp_path))[0] is TargetKind.PATH   # folder
    assert classify_target(str(tmp_path / "nope.txt"))[0] is TargetKind.DENIED


def test_open_app_from_natural_sentences(launched):
    assert handle_open_command("buka notepad yuna") == "Notepad sudah aku buka, Revs."
    assert handle_open_command("tolong bukain vs code dong") == "VS Code sudah aku buka, Revs."
    assert launched == ["C:/fake/notepad.exe", "C:/fake/vscode.exe"]
    assert handle_open_command("kapan buka puasa?") is None       # bukan perintah → ke chat biasa


def test_missing_app_is_reported_not_faked(monkeypatch, launched):
    monkeypatch.setattr(apps, "resolve", lambda key: None)
    reply = handle_open_command("buka whatsapp")
    assert "nggak menemukan WhatsApp" in reply and launched == []


def test_open_known_folder_and_path_with_trailing_words(tmp_path, monkeypatch, launched):
    downloads = tmp_path / "Unduhan"
    downloads.mkdir()
    monkeypatch.setattr(folders, "_registry_path", lambda value: str(downloads))
    assert handle_open_command("buka folder downloads dong") == f"Berhasil membuka: {downloads}"

    project = tmp_path / "Kuliah Semester 1"
    project.mkdir()
    assert handle_open_command(f"buka folder {project} ya") == f"Berhasil membuka: {project}"

    odd = tmp_path / "Arsip ya"                                    # nama folder memang diakhiri "ya"
    odd.mkdir()
    assert handle_open_command(f"buka {odd}") == f"Berhasil membuka: {odd}"
    assert launched == [str(downloads), str(project), str(odd)]


def test_open_command_in_chat_skips_the_model(monkeypatch, launched):
    from app.services import memory
    from app.services.chat import orchestrator

    def no_llm(*a, **k):
        raise AssertionError("perintah buka tidak boleh sampai ke model")

    monkeypatch.setattr(orchestrator, "stream_reply", no_llm)
    out = "".join(orchestrator.chat_stream("buka notepad yuna", "chat", "s1"))
    assert "Notepad sudah aku buka" in out
    assert [m["role"] for m in memory.get_history("s1", limit=10)] == ["user", "assistant"]


def test_prompts_forbid_pretending_to_open_apps():
    from app.services.chat.prompts import CODING_PROMPT, SYSTEM_PROMPT_CHAT

    for prompt in (SYSTEM_PROMPT_CHAT, CODING_PROMPT):
        assert "Jangan pernah berpura-pura" in prompt and "Notepad" in prompt
