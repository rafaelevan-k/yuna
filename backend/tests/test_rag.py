import pytest

from app.services import rag
from app.services.rag.bm25 import tokenize
from app.services.rag.indexer import chunk_text


def test_tokenize_splits_identifiers():
    toks = tokenize("getUserById snake_case_name HTTPServer")
    for t in ("getuserbyid", "get", "user", "by", "id", "snake", "case", "name", "http", "server"):
        assert t in toks


def test_chunk_text_overlap_and_line_numbers():
    text = "\n".join(f"line {i}" for i in range(1, 131))
    chunks = chunk_text(text, chunk_lines=60, overlap=10)
    assert [(s, e) for s, e, _ in chunks] == [(1, 60), (51, 110), (101, 130)]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "app" / "Http").mkdir(parents=True)
    (root / "node_modules" / "lib").mkdir(parents=True)
    (root / "app" / "Http" / "UserController.php").write_text(
        "<?php\nclass UserController {\n  public function store($request) {\n    // simpan user baru\n  }\n}\n")
    (root / "app" / "payment.py").write_text("def charge_invoice(invoice):\n    return stripe.charge(invoice.total)\n")
    (root / "node_modules" / "lib" / "UserController.js").write_text("ignored")
    (root / "logo.png").write_bytes(b"\x89PNG")
    return root


def test_index_and_retrieve(project):
    assert rag.index_status(project) is None
    assert rag.retrieve("user controller", project) == []

    meta = rag.index_project(project)
    assert meta["files"] == 2  # node_modules & png diabaikan

    hits = rag.retrieve("di mana UserController store?", project)
    assert hits and hits[0]["path"] == "app/Http/UserController.php"
    assert hits[0]["start"] == 1

    assert rag.retrieve("charge invoice", project)[0]["path"] == "app/payment.py"
    assert rag.retrieve("resep nasi goreng", project) == []  # tidak relevan → kosong
    assert rag.retrieve("charge invoice", None) == []  # sesi tanpa project


def test_each_project_has_its_own_index(project, tmp_path):
    other = tmp_path / "lain"
    other.mkdir()
    (other / "kasir.py").write_text("def hitung_kembalian(bayar, total):\n    return bayar - total\n")
    (other / "stok.py").write_text("def kurangi_stok(barang, jumlah):\n    barang.stok -= jumlah\n")
    (other / "laporan.py").write_text("def laporan_harian(tanggal):\n    return []\n")
    rag.index_project(project)
    rag.index_project(other)
    assert rag.retrieve("hitung kembalian", other)[0]["path"] == "kasir.py"
    assert rag.retrieve("hitung kembalian", project) == []
    assert rag.index_status(project)["files"] == 2


def wait_ready(client, sid, timeout=10):
    import time

    end = time.time() + timeout
    while time.time() < end:
        p = client.get(f"/api/sessions/{sid}/project").json()["project"]
        if p and p["state"] != "indexing":
            return p
        time.sleep(0.05)
    raise AssertionError("index tidak selesai")


def test_session_project_api(client, project):
    assert client.get("/api/sessions/s1/project").json() == {"project": None}

    r = client.put("/api/sessions/s1/project", json={"path": str(project)})
    assert r.status_code == 200
    assert r.json()["project"]["name"] == "proj"
    p = wait_ready(client, "s1")
    assert p["state"] == "ready" and p["files"] == 2

    # Sesi lain tetap tanpa project; daftar project terakhir berisi project ini
    assert client.get("/api/sessions/s2/project").json() == {"project": None}
    recent = client.get("/api/projects").json()["projects"]
    assert [x["root"] for x in recent] == [str(project.resolve())]

    # Path salah ditolak dengan alasan yang jelas
    bad = client.put("/api/sessions/s1/project", json={"path": str(project / "nope")})
    assert bad.status_code == 400 and "tidak ditemukan" in bad.json()["detail"]


def test_project_path_is_validated(client, project):
    from app.services import projects

    assert projects.resolve(f'"{project}"') == str(project.resolve())  # tanda kutip dari Explorer
    for bad, reason in [("relatif/folder", "path lengkap"), (str(project / "app" / "payment.py"), "bukan folder")]:
        r = client.put("/api/sessions/s1/project", json={"path": bad})
        assert r.status_code == 400 and reason in r.json()["detail"]


def test_folder_picker_endpoint(client, monkeypatch):
    from app.services import folder_picker

    monkeypatch.setattr(folder_picker, "pick_folder", lambda initial="": "E:/Project/App")
    assert client.post("/api/projects/pick").json() == {"path": "E:/Project/App"}
    monkeypatch.setattr(folder_picker, "pick_folder", lambda initial="": None)
    assert client.post("/api/projects/pick").json() == {"path": None}


def test_legacy_global_index_becomes_recent_project(client, project):
    import os

    from app.services.rag.indexer import index_path, legacy_index_path

    rag.index_project(project)
    os.replace(index_path(project), legacy_index_path())  # simulasi index versi lama
    recent = client.get("/api/projects").json()["projects"]
    assert recent[0]["root"] == str(project.resolve()) and recent[0]["state"] == "ready"
    assert not legacy_index_path().exists()


def test_deleting_session_forgets_its_project(client, project):
    from app.services import memory

    client.put("/api/sessions/s1/project", json={"path": str(project)})
    memory.delete_session("s1")
    assert client.get("/api/sessions/s1/project").json() == {"project": None}


def test_coding_mode_uses_the_session_project(project, monkeypatch):
    from app.services import memory
    from app.services.chat import orchestrator

    rag.index_project(project)
    memory.set_session_project("s", str(project.resolve()))
    seen = {}

    def fake(provider, model, system, messages, mode, **kw):
        seen["messages"] = messages
        yield "ok"

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    "".join(orchestrator.chat_stream("jelaskan UserController store", "coding", "s"))
    last = seen["messages"][-1]["content"]
    assert "Potongan kode project yang relevan" in last and "UserController.php (baris 1-6)" in last
    assert f"Project sesi ini: {project.resolve()}" in last

    # Sesi coding lain tanpa project → tidak ada kode project
    "".join(orchestrator.chat_stream("jelaskan UserController store", "coding", "lain"))
    assert "Potongan kode" not in seen["messages"][-1]["content"]
