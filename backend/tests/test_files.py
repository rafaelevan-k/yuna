import io

from app.services import files


def test_upload_strips_path_traversal(client, data_dir):
    r = client.post("/api/files", files={"file": ("../../evil.py", io.BytesIO(b"print(1)"))})
    assert r.status_code == 200
    assert r.json() == {"filename": "evil.py"}
    assert (data_dir / "uploads" / "evil.py").is_file()
    assert not (data_dir / "evil.py").exists()


def test_upload_rejects_executables(client):
    r = client.post("/api/files", files={"file": ("virus.exe", io.BytesIO(b"MZ"))})
    assert r.status_code == 400


def test_upload_size_limit(client, monkeypatch, data_dir):
    monkeypatch.setenv("YUNA_MAX_UPLOAD_MB", "1")
    from app.core.config import get_settings
    get_settings.cache_clear()
    r = client.post("/api/files", files={"file": ("big.txt", io.BytesIO(b"x" * (1024 * 1024 + 1)))})
    assert r.status_code == 413
    assert not any((data_dir / "uploads").iterdir())


def test_upload_does_not_overwrite(client):
    for _ in range(2):
        r = client.post("/api/files", files={"file": ("a.txt", io.BytesIO(b"hi"))})
    assert r.json() == {"filename": "a (1).txt"}
    assert sorted(client.get("/api/files").json()["files"]) == ["a (1).txt", "a.txt"]


def test_read_text_marks_truncation(uploads):
    uploads("long.txt", b"a" * 200)
    out = files.read_text("long.txt", max_chars=50)
    assert out.startswith("a" * 50) and "dipotong" in out


def test_image_loaded_as_attachment(uploads):
    uploads("pic.png", b"\x89PNG")
    note, images = files.load_for_prompt("pic.png")
    assert "pic.png" in note
    assert images[0]["media_type"] == "image/png"
