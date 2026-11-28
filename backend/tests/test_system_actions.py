import pytest

from app.services.system_actions import TargetKind, classify_target, extract_open_target


@pytest.mark.parametrize("text,expected", [
    ("aku lagi open minded nih", None),
    ("gimana cara run laravel?", None),
    ("buka notepad", "notepad"),
    ("Yuna, tolong buka chrome", "chrome"),
])
def test_open_command_must_start_message(text, expected):
    assert extract_open_target(text) == expected


def test_classify_targets(tmp_path):
    exe = tmp_path / "x.exe"
    exe.write_bytes(b"MZ")
    doc = tmp_path / "x.pdf"
    doc.write_bytes(b"%PDF")

    assert classify_target("notepad")[0] is TargetKind.APP
    assert classify_target("calc")[0] is TargetKind.NONE          # bukan whitelist
    assert classify_target("file laporan.pdf")[0] is TargetKind.NONE
    assert classify_target(str(exe))[0] is TargetKind.DENIED      # file eksekusi
    assert classify_target(str(doc))[0] is TargetKind.PATH
    assert classify_target(str(tmp_path))[0] is TargetKind.PATH   # folder
    assert classify_target(str(tmp_path / "nope.txt"))[0] is TargetKind.DENIED
