"""Riwayat percakapan per sesi (SQLite)."""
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


def get_history(session_id: str, limit: int = 20) -> list[dict[str, str]]:
    """N pesan terakhir, urut dari lama ke baru."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT role, content FROM session_messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r, "content": c} for r, c in reversed(rows)]


def list_messages(session_id: str, limit: int = 200) -> list[dict[str, str]]:
    """Seperti get_history, tapi dengan timestamp (untuk ditampilkan di UI)."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT role, content, timestamp FROM session_messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r, "content": c, "timestamp": t} for r, c, t in reversed(rows)]


def clear_session(session_id: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM session_messages WHERE session_id = ?", (session_id,))
