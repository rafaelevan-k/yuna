import sqlite3
from datetime import datetime
import os

DB_PATH = "data/chat_history.db"

# Pastikan folder data ada
os.makedirs("data", exist_ok=True)

def save_chat(user, ai, ai_name, mode):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user TEXT,
            ai TEXT,
            ai_name TEXT,
            mode TEXT,
            timestamp TEXT
        )
    """)

    cursor.execute(
        """
        INSERT INTO chats (user, ai, ai_name, mode, timestamp)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user, ai, ai_name, mode, datetime.now().isoformat())
    )

    conn.commit()
    conn.close()
