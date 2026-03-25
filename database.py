import sqlite3
from config import DATABASE_PATH


def _connect():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _connect()
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS servers (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            name      TEXT    NOT NULL,
            url       TEXT    NOT NULL UNIQUE,
            added_by  INTEGER,
            added_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username    TEXT,
            added_by    INTEGER,
            added_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    conn.close()


# ── Servers ────────────────────────────────────────────────────────────────────

def add_server(name: str, url: str, added_by: int) -> bool:
    """Returns True on success, False if the URL already exists."""
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO servers (name, url, added_by) VALUES (?, ?, ?)",
            (name, url, added_by),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def remove_server(server_id: int) -> bool:
    conn = _connect()
    cur = conn.execute("DELETE FROM servers WHERE id = ?", (server_id,))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def get_all_servers() -> list[sqlite3.Row]:
    conn = _connect()
    rows = conn.execute(
        "SELECT id, name, url, added_at FROM servers ORDER BY id"
    ).fetchall()
    conn.close()
    return rows


# ── Users ──────────────────────────────────────────────────────────────────────

def add_user(telegram_id: int, username: str, added_by: int) -> bool:
    conn = _connect()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO users (telegram_id, username, added_by) VALUES (?, ?, ?)",
            (telegram_id, username, added_by),
        )
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()


def remove_user(telegram_id: int) -> bool:
    conn = _connect()
    cur = conn.execute("DELETE FROM users WHERE telegram_id = ?", (telegram_id,))
    conn.commit()
    conn.close()
    return cur.rowcount > 0


def get_all_users() -> list[sqlite3.Row]:
    conn = _connect()
    rows = conn.execute(
        "SELECT telegram_id, username, added_at FROM users ORDER BY added_at"
    ).fetchall()
    conn.close()
    return rows


def is_user_allowed(telegram_id: int) -> bool:
    conn = _connect()
    row = conn.execute(
        "SELECT 1 FROM users WHERE telegram_id = ?", (telegram_id,)
    ).fetchone()
    conn.close()
    return row is not None
