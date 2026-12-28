"""SQLite access. Short-lived connections; WAL mode allows concurrent readers."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import config

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_db() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA_PATH.read_text())
        _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Additive migrations for databases created by older versions."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(etfs)")}
    if "history_backfilled" not in cols:
        conn.execute(
            "ALTER TABLE etfs ADD COLUMN history_backfilled INTEGER NOT NULL DEFAULT 0"
        )
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(lots)")}
    if "owner_id" not in cols:
        # Existing lots stay NULL (unassigned); the UI asks who they belong to.
        conn.execute("ALTER TABLE lots ADD COLUMN owner_id INTEGER REFERENCES owners(id)")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows) -> list[dict]:
    return [dict(r) for r in rows]
