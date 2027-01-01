"""Verify ordinary installation cannot silently consume a historical store."""
import os
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest


@pytest.mark.reconciliation_e2e
def test_legacy_refused(tmp_path):
    db = tmp_path / "old.sqlite"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE base_schemageneration (generation INTEGER)")
        conn.execute("INSERT INTO base_schemageneration VALUES (2)")
        conn.commit()
    before = db.read_bytes()
    for command in ("migrate", "seed"):
        result = subprocess.run([sys.executable, "manage.py", command],
                                env={"PATH": os.environ["PATH"], "ARTHEXIS_DATABASE_PATH": str(db)},
                                capture_output=True)
        assert result.returncode and b"Refusing migration" in result.stderr
        assert db.read_bytes() == before


@pytest.mark.reconciliation_e2e
def test_legacy_transition():
    subprocess.run([sys.executable, "transition/v4/rehearse.py"], check=True, timeout=240)
