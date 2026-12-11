"""
Model avatar kustom untuk Yuna Desktop (data/avatars).

Hanya file VRM yang diterima. Pemeriksaannya berlapis, karena ekstensi saja mudah dipalsukan:
  1. nama file harus berakhiran .vrm
  2. isinya harus GLB (glTF biner) versi 2 yang utuh: magic "glTF", panjang di header sama
     dengan ukuran file, dan chunk pertama berupa JSON
  3. JSON-nya harus memakai ekstensi VRM ("VRM" untuk VRM 0.x, "VRMC_vrm" untuk VRM 1.0)
File yang gagal salah satu pemeriksaan tidak pernah disimpan.

Daftar model ada di data/avatars/index.json; file modelnya diberi nama <id>.vrm, jadi nama
dari pengguna tidak pernah dipakai sebagai path.
"""
import json
import os
import struct
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings

KINDS = ("2.5d", "3d")
NAME_MAX = 60
GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A  # "JSON"
VRM_EXTENSIONS = {"VRM", "VRMC_vrm"}
MAX_JSON_CHUNK = 64 * 1024 * 1024
ID_PATTERN = r"^[0-9a-f]{32}$"

_lock = threading.Lock()


class AvatarError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def avatars_dir() -> Path:
    d = get_settings().avatars_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path() -> Path:
    return avatars_dir() / "index.json"


def _read_index() -> list[dict]:
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [a for a in data if isinstance(a, dict) and (avatars_dir() / f"{a.get('id')}.vrm").is_file()] if isinstance(data, list) else []


def _write_index(items: list[dict]) -> None:
    tmp = _index_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, _index_path())


def list_avatars() -> list[dict]:
    with _lock:
        return _read_index()


def avatar_path(avatar_id: str) -> Path | None:
    """Path file model untuk id ini, atau None kalau tidak ada di daftar."""
    with _lock:
        if not any(a["id"] == avatar_id for a in _read_index()):
            return None
    path = avatars_dir() / f"{avatar_id}.vrm"
    return path if path.is_file() else None


def delete_avatar(avatar_id: str) -> bool:
    with _lock:
        items = _read_index()
        rest = [a for a in items if a["id"] != avatar_id]
        if len(rest) == len(items):
            return False
        _write_index(rest)
    (avatars_dir() / f"{avatar_id}.vrm").unlink(missing_ok=True)
    return True


# ------------------------------------------------------------------ validasi
def clean_name(raw: str | None) -> str:
    name = " ".join((raw or "").split())
    if not name:
        raise AvatarError("Nama model wajib diisi.")
    if len(name) > NAME_MAX:
        raise AvatarError(f"Nama model maksimal {NAME_MAX} karakter.")
    return name


def check_kind(raw: str | None) -> str:
    kind = (raw or "").strip().lower()
    if kind not in KINDS:
        raise AvatarError("Jenis model harus 2.5D atau 3D.")
    return kind


def check_filename(raw: str | None) -> None:
    if os.path.splitext(os.path.basename((raw or "").replace("\\", "/")))[1].lower() != ".vrm":
        raise AvatarError("Hanya file .vrm yang bisa diupload.", 415)


def check_vrm(path: Path) -> None:
    """Pastikan file di path benar-benar VRM (GLB v2 + ekstensi VRM). Raise AvatarError kalau bukan."""
    not_vrm = AvatarError("File ini bukan model VRM yang valid.", 415)
    size = path.stat().st_size
    with open(path, "rb") as f:
        header = f.read(20)
        if len(header) < 20:
            raise not_vrm
        magic, version, length, chunk_len, chunk_type = struct.unpack("<4sIIII", header)
        if magic != GLB_MAGIC or version != 2 or length != size:
            raise not_vrm
        if chunk_type != CHUNK_JSON or not 0 < chunk_len <= min(MAX_JSON_CHUNK, size - 20):
            raise not_vrm
        raw = f.read(chunk_len)
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise not_vrm from None
    if not isinstance(doc, dict):
        raise not_vrm
    used = doc.get("extensionsUsed") or []
    exts = doc.get("extensions") or {}
    if not isinstance(used, list) or not isinstance(exts, dict):
        raise not_vrm
    if not VRM_EXTENSIONS & (set(u for u in used if isinstance(u, str)) | set(exts)):
        raise not_vrm


# ------------------------------------------------------------------ upload
async def save_avatar(upload, name: str | None, kind: str | None) -> dict:
    """Simpan model VRM dari UploadFile (streaming). Return entri daftarnya."""
    name = clean_name(name)
    kind = check_kind(kind)
    check_filename(upload.filename)

    settings = get_settings()
    max_bytes = settings.max_avatar_mb * 1024 * 1024
    directory = avatars_dir()
    fd, tmp_name = tempfile.mkstemp(suffix=".part", dir=directory)
    tmp = Path(tmp_name)
    size = 0
    try:
        with os.fdopen(fd, "wb") as f:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise AvatarError(f"File terlalu besar (maks {settings.max_avatar_mb} MB).", 413)
                f.write(chunk)
        check_vrm(tmp)

        avatar = {
            "id": uuid.uuid4().hex,
            "name": name,
            "kind": kind,
            "size": size,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with _lock:
            items = _read_index()
            if any(a["name"].casefold() == name.casefold() for a in items):
                raise AvatarError(f"Sudah ada model bernama '{name}'. Pakai nama lain.", 409)
            os.replace(tmp, directory / f"{avatar['id']}.vrm")
            _write_index([*items, avatar])
        return avatar
    finally:
        tmp.unlink(missing_ok=True)
