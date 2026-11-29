"""
Project (folder kode) untuk mode coding.

Setiap sesi coding memilih project-nya sendiri (seperti Claude desktop). Saat
project dipilih dan belum punya index, index dibuat di background; jawaban
Yuna di sesi itu memakai potongan kode dari project tersebut.
"""
import logging
import os
import threading
from pathlib import Path

from app.services import memory
from app.services.rag import index_project, index_status
from app.services.rag.indexer import legacy_index_path, normalize_root

logger = logging.getLogger(__name__)

_indexing: set[str] = set()          # project yang sedang di-index
_errors: dict[str, str] = {}         # error index terakhir per project
_lock = threading.Lock()


class ProjectError(ValueError):
    pass


def resolve(path: str) -> str:
    """Path folder yang valid (absolut, dinormalisasi), atau ProjectError dengan alasan yang jelas."""
    raw = (path or "").strip().strip('"')
    if not raw:
        raise ProjectError("Path folder masih kosong.")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        raise ProjectError("Tulis path lengkap, mis. E:\\Project\\AppKamu.")
    p = normalize_root(p)
    if not p.exists():
        raise ProjectError("Folder tidak ditemukan.")
    if not p.is_dir():
        raise ProjectError("Itu file, bukan folder.")
    if p.parent == p:
        raise ProjectError("Pilih folder project, bukan root drive.")
    return str(p)


def info(root: str) -> dict:
    """{root, name, state, files, chunks, indexed_at, error}. state: ready | indexing | none | missing | error."""
    meta = index_status(root)
    with _lock:
        busy = root in _indexing
        error = _errors.get(root)
    exists = Path(root).is_dir()
    if not exists:
        state = "missing"
    elif busy:
        state = "indexing"
    elif meta:
        state = "ready"
    elif error:
        state = "error"
    else:
        state = "none"  # belum pernah di-index (akan dibuat saat dipilih)
    return {
        "root": root,
        "name": Path(root).name or root,
        "state": state,
        "files": meta["files"] if meta else 0,
        "chunks": meta["chunks"] if meta else 0,
        "indexed_at": meta["created_at"] if meta else None,
        "error": error if state == "error" else ("Folder sudah tidak ada." if state == "missing" else None),
    }


def _index_worker(root: str) -> None:
    try:
        index_project(root)
        with _lock:
            _errors.pop(root, None)
    except Exception as e:  # folder kosong / tidak bisa dibaca
        logger.warning("Index project %s gagal: %s", root, e)
        with _lock:
            _errors[root] = str(e)
    finally:
        with _lock:
            _indexing.discard(root)


def start_index(root: str, force: bool = False) -> None:
    """Index di background (tidak menahan request). force=True untuk index ulang."""
    with _lock:
        if root in _indexing:
            return
        if not force and index_status(root):
            return
        _indexing.add(root)
        _errors.pop(root, None)
    threading.Thread(target=_index_worker, args=(root,), daemon=True, name="yuna-index").start()


def _migrate_legacy() -> None:
    """Index versi lama (satu project global di Settings) → jadi project terakhir."""
    legacy = legacy_index_path()
    if not legacy.exists():
        return
    try:
        import json

        root = json.loads(legacy.read_text(encoding="utf-8"))["meta"]["root"]
        from app.services.rag.indexer import index_path

        target = index_path(root)
        if not target.exists():
            os.replace(legacy, target)
        else:
            legacy.unlink()
        memory.add_recent_project(root)
    except Exception as e:
        logger.warning("Migrasi index lama gagal: %s", e)


def recent(limit: int = 8) -> list[dict]:
    _migrate_legacy()
    return [info(root) for root in memory.recent_projects(limit)]


def set_for_session(session_id: str, path: str) -> dict:
    root = resolve(path)
    memory.set_session_project(session_id, root)
    start_index(root)
    return info(root)


def for_session(session_id: str) -> dict | None:
    root = memory.get_session_project(session_id)
    return info(root) if root else None


def reindex(path: str) -> dict:
    root = resolve(path)
    start_index(root, force=True)
    return info(root)
