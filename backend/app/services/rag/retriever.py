"""Mengambil potongan kode yang relevan dari index sebuah project."""
import json
import threading
from collections import OrderedDict
from pathlib import Path

from app.services.rag.bm25 import BM25, tokenize
from app.services.rag.indexer import index_path

MIN_SCORE = 1.0          # skor BM25 minimum supaya dianggap relevan
RELATIVE_CUTOFF = 0.35   # buang hasil yang jauh di bawah hasil terbaik
CACHE_PROJECTS = 4       # index project yang disimpan di memori sekaligus

# index file → (mtime, data, bm25)
_cache: "OrderedDict[str, tuple[int, dict, BM25]]" = OrderedDict()
_lock = threading.Lock()


def _load(root: str | Path | None):
    if not root:
        return None, None
    path = index_path(root)
    if not path.exists():
        return None, None
    key, mtime = str(path), path.stat().st_mtime_ns
    with _lock:
        hit = _cache.get(key)
        if hit is None or hit[0] != mtime:
            data = json.loads(path.read_text(encoding="utf-8"))
            hit = (mtime, data, BM25.from_dict(data["bm25"]))
            _cache[key] = hit
        _cache.move_to_end(key)
        while len(_cache) > CACHE_PROJECTS:
            _cache.popitem(last=False)
        return hit[1], hit[2]


def index_status(root: str | Path | None) -> dict | None:
    """Meta index project ini ({root, files, chunks, created_at}), atau None kalau belum di-index."""
    data, _ = _load(root)
    return data["meta"] if data else None


def retrieve(query: str, root: str | Path | None, k: int = 5) -> list[dict]:
    """[{'path', 'start', 'end', 'text', 'score'}] dari project ini; kosong kalau tidak ada yang relevan.

    Potongan yang bertumpuk (chunk bersebelahan dari file yang sama berbagi OVERLAP_LINES baris)
    hanya diambil yang skornya tertinggi, supaya kuota konteks tidak habis untuk baris yang sama."""
    data, bm25 = _load(root)
    if not data:
        return []
    hits = bm25.search(tokenize(query), k=k * 3)
    if not hits:
        return []
    top = hits[0][1]
    picked: list[dict] = []
    for i, score in hits:
        if score < MIN_SCORE or score < top * RELATIVE_CUTOFF:
            break  # urut menurun: sisanya pasti lebih rendah
        chunk = data["chunks"][i]
        if any(_overlaps(chunk, p) for p in picked):
            continue
        picked.append({**chunk, "score": round(score, 2)})
        if len(picked) == k:
            break
    return picked


def _overlaps(a: dict, b: dict) -> bool:
    return a["path"] == b["path"] and a["start"] <= b["end"] and b["start"] <= a["end"]
