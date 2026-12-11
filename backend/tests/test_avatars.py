import io
import json
import struct

import pytest


def glb(doc: dict | None = None, *, magic=b"glTF", version=2, bad_length=False, chunk=b"JSON") -> bytes:
    if doc is None:
        doc = {"asset": {"version": "2.0"}, "extensionsUsed": ["VRMC_vrm"], "extensions": {"VRMC_vrm": {}}}
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<I4s", len(js), chunk) + js
    total = 12 + len(body)
    return struct.pack("<4sII", magic, version, total + (1 if bad_length else 0)) + body


def upload(client, content: bytes, filename="yuna.vrm", name="Yuna Pantai", kind="3d"):
    return client.post(
        "/api/avatars",
        data={"name": name, "kind": kind},
        files={"file": (filename, io.BytesIO(content), "application/octet-stream")},
    )


def stored_files(data_dir):
    return sorted(p.name for p in (data_dir / "avatars").iterdir() if p.name != "index.json")


def test_upload_vrm_then_reuse(client, data_dir):
    r = upload(client, glb(), kind="2.5d")
    assert r.status_code == 201
    avatar = r.json()
    assert avatar["name"] == "Yuna Pantai" and avatar["kind"] == "2.5d"

    listed = client.get("/api/avatars").json()["avatars"]
    assert [a["id"] for a in listed] == [avatar["id"]]

    f = client.get(f"/api/avatars/{avatar['id']}/file")
    assert f.status_code == 200 and f.content == glb()
    assert f.headers["content-type"] == "model/gltf-binary"


def test_accepts_vrm0(client):
    doc = {"asset": {"version": "2.0"}, "extensionsUsed": ["VRM"], "extensions": {"VRM": {}}}
    assert upload(client, glb(doc)).status_code == 201


@pytest.mark.parametrize("filename", ["yuna.glb", "yuna.png", "yuna.exe", "yuna.vrm.exe", "yuna", "vrm"])
def test_rejects_other_extensions(client, data_dir, filename):
    r = upload(client, glb(), filename=filename)
    assert r.status_code == 415
    assert stored_files(data_dir) == []


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"MZ\x90\x00 this is an exe",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
        glb(magic=b"glTx"),
        glb(version=1),
        glb(bad_length=True),
        glb(chunk=b"BIN\x00"),
        glb({"asset": {"version": "2.0"}}),  # glTF biasa tanpa VRM
        glb({"asset": {"version": "2.0"}, "extensionsUsed": ["KHR_materials_unlit"]}),
        b"glTF" + struct.pack("<III", 2, 20, 8) + b"JSON" + b"\xff\xfe{not json",
    ],
)
def test_rejects_fake_vrm(client, data_dir, content):
    r = upload(client, content)
    assert r.status_code == 415
    assert stored_files(data_dir) == []
    assert client.get("/api/avatars").json()["avatars"] == []


def test_rejects_bad_kind_and_empty_name(client, data_dir):
    assert upload(client, glb(), kind="4d").status_code == 400
    assert upload(client, glb(), name="   ").status_code == 400
    assert stored_files(data_dir) == []


def test_rejects_duplicate_name(client, data_dir):
    assert upload(client, glb(), name="Yuna").status_code == 201
    r = upload(client, glb(), name="  yuna ")
    assert r.status_code == 409
    assert len(stored_files(data_dir)) == 1


def test_size_limit(client, monkeypatch, data_dir):
    monkeypatch.setenv("YUNA_MAX_AVATAR_MB", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()
    big = glb({"asset": {}, "extensionsUsed": ["VRMC_vrm"], "pad": "x" * (1024 * 1024)})
    assert upload(client, big).status_code == 413
    assert stored_files(data_dir) == []


def test_delete(client, data_dir):
    avatar_id = upload(client, glb()).json()["id"]
    assert client.delete(f"/api/avatars/{avatar_id}").status_code == 204
    assert stored_files(data_dir) == []
    assert client.get(f"/api/avatars/{avatar_id}/file").status_code == 404
    assert client.delete(f"/api/avatars/{avatar_id}").status_code == 404


def test_file_route_rejects_path_tricks(client):
    assert client.get("/api/avatars/..%2Findex.json/file").status_code in (404, 422)
    assert client.get("/api/avatars/index/file").status_code == 422
