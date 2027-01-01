"""Reject cross-generation migration before Django can modify an existing store."""
from contextlib import closing
from pathlib import Path
import sqlite3


def require_current(path):
    database = Path(path)
    if not database.exists():
        return
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            return
        try:
            if db.execute("SELECT generation FROM base_schemageneration").fetchall() == [(4,)]:
                return
        except sqlite3.OperationalError:
            pass
    raise RuntimeError("Expected a fresh store or verified 4.0 database. Refusing migration.")
