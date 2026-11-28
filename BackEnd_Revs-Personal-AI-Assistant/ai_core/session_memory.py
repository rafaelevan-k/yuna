import sqlite3
from datetime import datetime
import os
from typing import List, Dict

# ================================
# DATABASE SETUP
# ================================

DB_DIR = "data"
DB_PATH = os.path.join(DB_DIR, "session_memory.db")

os.makedirs(DB_DIR, exist_ok=True)
TOOL_PENDING = {}

def _get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db():
    conn = _get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS session_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


# ================================
# PUBLIC API
# ================================

def add_message(session_id: str, role: str, content: str) -> None:
    """
    Save a single message to session memory.
    role: 'user' | 'assistant'
    """
    conn = _get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO session_messages
        (session_id, role, content, timestamp)
        VALUES (?, ?, ?, ?)
        """,
        (
            session_id,
            role,
            content,
            datetime.now().isoformat()
        )
    )

    conn.commit()
    conn.close()


def get_context(session_id: str, limit: int = 6) -> List[Dict[str, str]]:
    """
    Retrieve last N messages for a session.
    Returned in chronological order.
    """
    conn = _get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT role, content
        FROM session_messages
        WHERE session_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (session_id, limit)
    )

    rows = cur.fetchall()
    conn.close()

    # reverse so oldest → newest
    rows.reverse()

    return [
        {"role": role, "content": content}
        for role, content in rows
    ]

# === TOOL PENDING ===
def set_tool_pending(session_id: str, path: str):
    TOOL_PENDING[session_id] = path

def pop_tool_pending(session_id: str):
    return TOOL_PENDING.pop(session_id, None)

def has_tool_pending(session_id: str) -> bool:
    return session_id in TOOL_PENDING

def clear_session(session_id: str) -> None:
    """
    Optional utility: wipe a session completely.
    """
    conn = _get_conn()
    cur = conn.cursor()

    cur.execute(
        "DELETE FROM session_messages WHERE session_id = ?",
        (session_id,)
    )

    conn.commit()
    conn.close()


# ================================
# INIT ON IMPORT
# ================================

init_db()
