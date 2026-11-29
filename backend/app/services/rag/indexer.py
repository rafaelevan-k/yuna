"""
Indexer project untuk mode coding.

CLI:
    python -m app.services.rag.indexer "E:\\Project\\AppKamu"
"""
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from app.core.config import get_settings
from app.services.rag.bm25 import BM25, tokenize

IGNORED_DIRS = {
    ".git", ".svn", ".hg", "node_modules", "vendor", "venv", ".venv", "env",
    "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build", "out",
    ".next", ".nuxt", ".output", "coverage", "storage", ".idea", ".vscode",
    "target", "bin", "obj",
}
ALLOWED_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".php", ".java", ".kt",
    ".go", ".rs", ".rb", ".cs", ".c", ".h", ".cpp", ".hpp", ".swift", ".dart",
    ".html", ".css", ".scss", ".sql", ".md", ".json", ".yml", ".yaml", ".toml", ".sh",
}
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 5000
CHUNK_LINES = 60
OVERLAP_LINES = 10


def normalize_root(root: str | Path) -> Path:
    return Path(root).expanduser().resolve()


def index_path(root: str | Path) -> Path:
    """Satu file index per project (nama dari hash path), jadi tiap sesi bisa pakai project berbeda."""
    key = os.path.normcase(str(normalize_root(root)))
    return get_settings().rag_dir / f"{hashlib.sha1(key.encode('utf-8')).hexdigest()[:16]}.json"


def legacy_index_path() -> Path:
    """Index versi lama (satu project global dari Settings)."""
    return get_settings().rag_dir / "index.json"


def chunk_text(text: str, chunk_lines: int = CHUNK_LINES, overlap: int = OVERLAP_LINES) -> list[tuple[int, int, str]]:
    """Potong per baris dengan overlap. Return [(start_line, end_line, teks)] (1-based)."""
    lines = text.splitlines()
    if not lines:
        return []
    chunks, start, step = [], 0, max(1, chunk_lines - overlap)
    while start < len(lines):
        end = min(len(lines), start + chunk_lines)
        body = "\n".join(lines[start:end])
        if body.strip():
            chunks.append((start + 1, end, body))
        if end == len(lines):
            break
        start += step
    return chunks


def iter_project_files(root: Path):
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        # buang folder yang diabaikan (dibandingkan per nama folder, bukan substring)
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".")]
        for name in filenames:
            path = Path(dirpath) / name
            if path.suffix.lower() not in ALLOWED_EXTENSIONS or name.endswith((".min.js", ".lock")):
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield path
            count += 1
            if count >= MAX_FILES:
                return


def index_project(root: str | Path) -> dict:
    root = normalize_root(root)
    if not root.is_dir():
        raise ValueError(f"Folder tidak ditemukan: {root}")

    chunks, docs, files = [], [], 0
    for path in iter_project_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        file_chunks = chunk_text(text)
        if file_chunks:
            files += 1
        for start, end, body in file_chunks:
            chunks.append({"path": rel, "start": start, "end": end, "text": body})
            # nama file ikut di-index supaya "controller user" menemukan UserController.php
            docs.append(tokenize(f"{rel}\n{body}"))

    if not chunks:
        raise ValueError("Tidak ada file kode yang bisa di-index di folder itu.")

    meta = {"root": str(root), "files": files, "chunks": len(chunks), "created_at": time.time()}
    data = {"version": 1, "meta": meta, "chunks": chunks, "bm25": BM25().build(docs).to_dict()}

    out = index_path(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, out)
    return meta


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else input("Path project: ").strip()
    info = index_project(target)
    print(f"Indexed {info['files']} file ({info['chunks']} potongan) dari {info['root']}")
