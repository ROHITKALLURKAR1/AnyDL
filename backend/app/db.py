import sqlite3
from contextlib import contextmanager
from .config import DB_PATH


def init_db():
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS downloads (
                id TEXT PRIMARY KEY,
                url TEXT,
                title TEXT,
                status TEXT,
                media_type TEXT,
                quality TEXT,
                container TEXT,
                file_path TEXT,
                size_bytes INTEGER,
                error TEXT,
                owner_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT
            )
        """)
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(downloads)").fetchall()
        }
        if "owner_id" not in columns:
            connection.execute("ALTER TABLE downloads ADD COLUMN owner_id TEXT")
        if "file_path" in columns:
            connection.execute("UPDATE downloads SET file_path=NULL")


@contextmanager
def db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()
