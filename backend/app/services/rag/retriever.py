"""Mengambil potongan kode yang relevan dari index project."""
import json
import threading

from app.services.rag.bm25 import BM25, tokenize
from app.services.rag.indexer import index_path

MIN_SCORE = 1.0          # skor BM25 minimum supaya dianggap relevan
RELATIVE_CUTOFF = 0.35   # buang hasil yang jauh di bawah hasil terbaik

_cache: dict = {"key": None, "data": None, "bm25": None}
_lock = threading.Lock()


def _load():
    path = index_path()
    if not path.exists():
        return None, None
    key = (str(path), path.stat().st_mtime_ns)
    with _lock:
        if _cache["key"] != key:
            data = json.loads(path.read_text(encoding="utf-8"))
            _cache.update(key=key, data=data, bm25=BM25.from_dict(data["bm25"]))
        return _cache["data"], _cache["bm25"]


def index_status() -> dict | None:
    data, _ = _load()
    return data["meta"] if data else None


def retrieve(query: str, k: int = 5) -> list[dict]:
    """[{'path', 'start', 'end', 'text', 'score'}] — kosong kalau tidak ada yang relevan."""
    data, bm25 = _load()
    if not data:
        return []
    hits = bm25.search(tokenize(query), k=k)
    if not hits:
        return []
    top = hits[0][1]
    return [
        {**data["chunks"][i], "score": round(score, 2)}
        for i, score in hits
        if score >= MIN_SCORE and score >= top * RELATIVE_CUTOFF
    ]
