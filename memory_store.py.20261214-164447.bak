import sqlite3
import re
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

DB_PATH = Path(__file__).resolve().parent / "data" / "aura_memory.db"
MAX_MEMORY_VALUE_LENGTH = 200
MAX_MEMORY_KEY_LENGTH = 50
SENSITIVE_KEY_RE = re.compile(
    r"\b(?:password|passcode|pin|api[_ -]?key|access[_ -]?key|"
    r"secret|token|credential|private[_ -]?key|bank|card|account)\b",
    re.I,
)
SENSITIVE_VALUE_RE = re.compile(
    r"\b(?:password|passcode|api[_ -]?key|access[_ -]?key|"
    r"secret|token|credential|private[_ -]?key)\b\s*[:=]"
    r"|(?:\d[ -]?){13,19}",
    re.I,
)


def is_safe_memory(category, key, value):
    if not all(isinstance(item, str) for item in (category, key, value)):
        return False

    category = category.strip().lower()
    key = key.strip().lower()
    value = value.strip()
    return bool(
        category
        and key
        and value
        and len(key) <= MAX_MEMORY_KEY_LENGTH
        and len(value) <= MAX_MEMORY_VALUE_LENGTH
        and not SENSITIVE_KEY_RE.search(key)
        and not SENSITIVE_VALUE_RE.search(value)
    )


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_memory():
    with closing(get_connection()) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                memory_key TEXT NOT NULL,
                memory_value TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(category, memory_key)
            )
        """)
        connection.commit()


def save_memory(category, key, value):
    if not all(isinstance(item, str) for item in (category, key, value)):
        return False

    category = category.strip().lower()
    key = key.strip().lower()
    value = value.strip()
    if not is_safe_memory(category, key, value):
        return False

    now = datetime.now(timezone.utc).isoformat()

    with closing(get_connection()) as connection:
        connection.execute("""
            INSERT INTO memories (
                category, memory_key, memory_value, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(category, memory_key)
            DO UPDATE SET
                memory_value = excluded.memory_value,
                updated_at = excluded.updated_at
        """, (category, key, value, now, now))
        connection.commit()

    return True


def get_memories(limit=30):
    if not isinstance(limit, int) or isinstance(limit, bool):
        raise TypeError("limit must be an integer")
    limit = max(0, min(limit, 100))

    with closing(get_connection()) as connection:
        rows = connection.execute("""
            SELECT category, memory_key, memory_value
            FROM memories
            ORDER BY updated_at DESC, category ASC, memory_key ASC
            LIMIT ?
        """, (limit,)).fetchall()

    return [dict(row) for row in rows]


def delete_memory(category, key):
    if not isinstance(category, str) or not isinstance(key, str):
        return False

    with closing(get_connection()) as connection:
        cursor = connection.execute("""
            DELETE FROM memories
            WHERE category = ? AND memory_key = ?
        """, (category.strip().lower(), key.strip().lower()))
        connection.commit()

    return cursor.rowcount > 0