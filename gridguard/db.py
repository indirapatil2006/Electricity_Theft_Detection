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
    con.commit()
    return con


if __name__ == "__main__":
    con = init_db()
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    print(f"Database ready at {con.execute('PRAGMA database_list').fetchone()[2]}")
    print(f"{len(tables)} tables: {', '.join(tables)}")
