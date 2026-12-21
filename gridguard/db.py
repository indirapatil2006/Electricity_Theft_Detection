"""Open the GridGuard AI database and create it (with all rules) if it does not exist yet."""
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "gridguard.db"   # can be changed with the GRIDGUARD_DB environment variable
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(path=None):
    """A connection with foreign keys switched ON (SQLite leaves them off by default)."""
    path = Path(path or os.environ.get("GRIDGUARD_DB") or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def init_db(path=None):
    """Create every table, rule and view. Safe to run again: it never deletes data."""
    con = connect(path)
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    _upgrade(con)
    con.commit()
    return con


def _upgrade(con):
    """Add columns that older databases do not have yet. Never deletes or changes existing data."""
    have = {r[1] for r in con.execute("PRAGMA table_info(datasets)")}
    if "is_archived" not in have:
        con.execute("ALTER TABLE datasets ADD COLUMN is_archived INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1))")
    if "archived_at" not in have:
        con.execute("ALTER TABLE datasets ADD COLUMN archived_at TEXT")
    if "archived_by" not in have:
        con.execute("ALTER TABLE datasets ADD COLUMN archived_by INTEGER REFERENCES employees(employee_id)")


if __name__ == "__main__":
    con = init_db()
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print(f"Database ready at {con.execute('PRAGMA database_list').fetchone()[2]}")
    print(f"{len(tables)} tables: {', '.join(tables)}")
