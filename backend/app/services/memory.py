"""Riwayat percakapan per sesi, daftar sesi, dan ringkasan auto compact (SQLite)."""
import re
import sqlite3
from contextlib import closing
from datetime import datetime

from app.core.config import get_settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS session_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_session_messages_session ON session_messages(session_id, id);

-- Daftar sesi untuk sidebar. title_source: auto (dari pesan pertama),
-- smart (dibuat model), manual (diganti user, tidak pernah ditimpa).
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL DEFAULT 'chat',
    title TEXT NOT NULL,
    title_source TEXT NOT NULL DEFAULT 'auto',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_mode_updated ON sessions(mode, updated_at);

-- Ringkasan pesan lama. Pesan dengan id <= upto_id sudah terwakili ringkasan,
-- jadi tidak dikirim lagi ke model (tetap tersimpan & tampil di UI).
CREATE TABLE IF NOT EXISTS session_summaries (
    session_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    upto_id INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

-- Project (folder kode) untuk mode coding: dipilih per sesi, dan daftar project terakhir
CREATE TABLE IF NOT EXISTS projects (
    root TEXT PRIMARY KEY,
    last_used TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS session_projects (
    session_id TEXT PRIMARY KEY,
    root TEXT NOT NULL
);
"""


_CHAT_ROLES = "('user', 'assistant')"


def _connect() -> sqlite3.Connection:
    path = get_settings().session_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.executescript(_SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Tambah kolom baru ke database lama tanpa menghapus data."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "context_used" not in columns:
        # Token konteks terakhir yang dilaporkan provider (NULL = belum ada / perlu dihitung ulang)
        conn.execute("ALTER TABLE sessions ADD COLUMN context_used INTEGER")
        conn.commit()
    message_columns = {row[1] for row in conn.execute("PRAGMA table_info(session_messages)")}
    if "attachment" not in message_columns:
        # Nama file yang dilampirkan ke pesan user (NULL = tanpa lampiran)
        conn.execute("ALTER TABLE session_messages ADD COLUMN attachment TEXT")
        conn.commit()


def add_message(session_id: str, role: str, content: str, attachment: str | None = None) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO session_messages (session_id, role, content, timestamp, attachment) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, datetime.now().isoformat(), attachment),
        )


def get_history(session_id: str, limit: int = 20, after_id: int = 0, with_ids: bool = False) -> list[dict]:
    """N pesan terakhir (setelah after_id), urut dari lama ke baru."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, role, content FROM session_messages WHERE session_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
            (session_id, after_id, limit),
        ).fetchall()
    return [
        {"id": i, "role": r, "content": c} if with_ids else {"role": r, "content": c}
        for i, r, c in reversed(rows)
    ]


def session_attachments(session_id: str) -> list[str]:
    """Nama file yang pernah dilampirkan di sesi ini, urut dari yang paling lama ke paling baru dipakai."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT attachment FROM session_messages WHERE session_id = ? AND attachment IS NOT NULL "
            "GROUP BY attachment ORDER BY MAX(id)",
            (session_id,),
        ).fetchall()
    return [r[0] for r in rows]


def list_messages(session_id: str, limit: int = 200) -> list[dict[str, str]]:
    """Semua pesan (termasuk yang sudah diringkas) dengan timestamp, untuk UI.
    Hanya pesan user/assistant: data versi lama bisa berisi role lain (mis. tool_pending)."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT role, content, timestamp, attachment FROM session_messages "
            f"WHERE session_id = ? AND role IN {_CHAT_ROLES} ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r, "content": c, "timestamp": t, "attachment": a} for r, c, t, a in reversed(rows)]


# ------------------------------------------------------------------ ringkasan
def get_summary(session_id: str) -> tuple[str, int]:
    """(ringkasan, upto_id). Belum pernah diringkas → ("", 0)."""
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT summary, upto_id FROM session_summaries WHERE session_id = ?", (session_id,)
        ).fetchone()
    return (row[0], row[1]) if row else ("", 0)


def set_summary(session_id: str, summary: str, upto_id: int) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            INSERT INTO session_summaries (session_id, summary, upto_id, updated_at) VALUES (?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                summary = excluded.summary, upto_id = excluded.upto_id, updated_at = excluded.updated_at
            """,
            (session_id, summary, upto_id, datetime.now().isoformat()),
        )


def clear_session(session_id: str) -> None:
    """Hapus isi percakapan (sesi tetap ada di daftar)."""
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM session_messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM session_summaries WHERE session_id = ?", (session_id,))


# ------------------------------------------------------------------ daftar sesi
TITLE_MAX_CHARS = 60


def fallback_title(text: str) -> str:
    """Judul sementara dari pesan pertama: dipotong rapi di batas kata."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= 48:
        return text or "Percakapan baru"
    cut = text[:48].rsplit(" ", 1)[0]
    return (cut or text[:48]).rstrip(" ,.;:") + "…"


def touch_session(session_id: str, mode: str, first_message: str) -> None:
    """Buat sesi kalau belum ada (judul dari pesan pertama), atau perbarui waktunya."""
    now = datetime.now().isoformat()
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            INSERT INTO sessions (id, mode, title, title_source, created_at, updated_at)
            VALUES (?, ?, ?, 'auto', ?, ?)
            ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at
            """,
            (session_id, mode, fallback_title(first_message), now, now),
        )


def get_session(session_id: str) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT id, mode, title, title_source, created_at, updated_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
    keys = ("id", "mode", "title", "title_source", "created_at", "updated_at")
    return dict(zip(keys, row)) if row else None


def set_title(session_id: str, title: str, source: str) -> bool:
    title = re.sub(r"\s+", " ", title).strip()[:TITLE_MAX_CHARS]
    if not title:
        return False
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "UPDATE sessions SET title = ?, title_source = ? WHERE id = ?", (title, source, session_id)
        )
    return cur.rowcount > 0


def _backfill_sessions(conn: sqlite3.Connection) -> None:
    """Percakapan lama (sebelum ada tabel sessions) ikut masuk daftar sebagai mode chat."""
    rows = conn.execute(
        """
        SELECT m.session_id, MIN(m.timestamp), MAX(m.timestamp),
               (SELECT content FROM session_messages f
                 WHERE f.session_id = m.session_id AND f.role = 'user' ORDER BY f.id LIMIT 1)
        FROM session_messages m
        WHERE m.session_id NOT IN (SELECT id FROM sessions)
        GROUP BY m.session_id
        """
    ).fetchall()
    conn.executemany(
        "INSERT OR IGNORE INTO sessions (id, mode, title, title_source, created_at, updated_at) "
        "VALUES (?, 'chat', ?, 'auto', ?, ?)",
        [(sid, fallback_title(first or ""), created, updated) for sid, created, updated, first in rows],
    )


def list_sessions(mode: str, limit: int = 100) -> list[dict]:
    with closing(_connect()) as conn, conn:
        _backfill_sessions(conn)
        rows = conn.execute(
            f"""
            SELECT s.id, s.title, s.title_source, s.updated_at,
                   (SELECT COUNT(*) FROM session_messages m WHERE m.session_id = s.id AND m.role IN {_CHAT_ROLES})
            FROM sessions s
            WHERE s.mode = ?
            ORDER BY s.updated_at DESC
            LIMIT ?
            """,
            (mode, limit),
        ).fetchall()
    return [
        {"id": i, "title": t, "title_source": src, "updated_at": u, "message_count": n}
        for i, t, src, u, n in rows
        if n > 0
    ]


def get_context_used(session_id: str) -> int | None:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT context_used FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return row[0] if row else None


def set_context_used(session_id: str, tokens: int | None) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("UPDATE sessions SET context_used = ? WHERE id = ?", (tokens, session_id))


def delete_session(session_id: str) -> None:
    """Hapus sesi beserta seluruh pesan dan ringkasannya."""
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM session_messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM session_summaries WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.execute("DELETE FROM session_projects WHERE session_id = ?", (session_id,))


# ------------------------------------------------------------------ project (mode coding)
def set_session_project(session_id: str, root: str) -> None:
    now = datetime.now().isoformat()
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO session_projects (session_id, root) VALUES (?, ?) "
            "ON CONFLICT(session_id) DO UPDATE SET root = excluded.root",
            (session_id, root),
        )
        conn.execute(
            "INSERT INTO projects (root, last_used) VALUES (?, ?) "
            "ON CONFLICT(root) DO UPDATE SET last_used = excluded.last_used",
            (root, now),
        )


def get_session_project(session_id: str) -> str | None:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT root FROM session_projects WHERE session_id = ?", (session_id,)).fetchone()
    return row[0] if row else None


def add_recent_project(root: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO projects (root, last_used) VALUES (?, ?) ON CONFLICT(root) DO NOTHING",
            (root, datetime.now().isoformat()),
        )


def recent_projects(limit: int = 8) -> list[str]:
    with closing(_connect()) as conn:
        rows = conn.execute("SELECT root FROM projects ORDER BY last_used DESC LIMIT ?", (limit,)).fetchall()
    return [r[0] for r in rows]


def forget_project(root: str) -> None:
    """Hapus dari daftar project terakhir (sesi lama yang memakainya tidak berubah)."""
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM projects WHERE root = ?", (root,))
