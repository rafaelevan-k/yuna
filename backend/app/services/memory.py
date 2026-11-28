"""Riwayat percakapan per sesi + ringkasan hasil auto compact (SQLite)."""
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

-- Ringkasan pesan lama. Pesan dengan id <= upto_id sudah terwakili ringkasan,
-- jadi tidak dikirim lagi ke model (tetap tersimpan & tampil di UI).
CREATE TABLE IF NOT EXISTS session_summaries (
    session_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    upto_id INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    path = get_settings().session_db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.executescript(_SCHEMA)
    return conn


def add_message(session_id: str, role: str, content: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO session_messages (session_id, role, content, timestamp) VALUES (?, ?, ?, ?)",
            (session_id, role, content, datetime.now().isoformat()),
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


def list_messages(session_id: str, limit: int = 200) -> list[dict[str, str]]:
    """Semua pesan (termasuk yang sudah diringkas) dengan timestamp, untuk UI."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT role, content, timestamp FROM session_messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r, "content": c, "timestamp": t} for r, c, t in reversed(rows)]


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
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM session_messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM session_summaries WHERE session_id = ?", (session_id,))
