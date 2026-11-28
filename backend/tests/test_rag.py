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
    assert rag.index_status() is None
    assert rag.retrieve("user controller") == []

    meta = rag.index_project(project)
    assert meta["files"] == 2  # node_modules & png diabaikan

    hits = rag.retrieve("di mana UserController store?")
    assert hits and hits[0]["path"] == "app/Http/UserController.php"
    assert hits[0]["start"] == 1

    assert rag.retrieve("charge invoice")[0]["path"] == "app/payment.py"
    assert rag.retrieve("resep nasi goreng") == []  # tidak relevan → kosong


def test_rag_api(client, project):
    assert client.get("/api/rag").json()["indexed"] is False
    r = client.post("/api/rag/index", json={"path": str(project)})
    assert r.status_code == 200 and r.json()["files"] == 2
    assert client.post("/api/rag/index", json={"path": str(project / "nope")}).status_code == 400


def test_coding_mode_gets_project_context(project, monkeypatch):
    from app.services.chat import orchestrator

    rag.index_project(project)
    seen = {}

    def fake(provider, model, system, messages, mode, **kw):
        seen["messages"] = messages
        yield "ok"

    monkeypatch.setattr(orchestrator, "stream_reply", fake)
    "".join(orchestrator.chat_stream("jelaskan UserController store", "coding", "s"))
    last = seen["messages"][-1]["content"]
    assert "Potongan kode project" in last and "UserController.php (baris 1-6)" in last
