"""Shared synthetic SQLite source and isolated rehearsal CLI for tests."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def legacy_installation(root: Path) -> Path:
    root.mkdir()
    database = root / "db.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE django_migrations "
            "(id INTEGER PRIMARY KEY, app TEXT, name TEXT, applied TEXT)"
        )
        connection.execute(
            "INSERT INTO django_migrations(app, name, applied) "
            "VALUES ('core', '0001_initial', '2024-01-01')"
        )
        connection.execute(
            "CREATE TABLE core_energytariff "
            "(id INTEGER PRIMARY KEY, price_mxn NUMERIC)"
        )
        connection.execute(
            "INSERT INTO core_energytariff(price_mxn) VALUES (2.75)"
        )
    (root / "VERSION").write_text("0.9.0\n", encoding="utf-8")
    return database


def run_rehearsal(
    legacy: Path,
    output: Path,
    *extra: str,
    data_dir: Path,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["ARTHEXIS_DATA_DIR"] = str(data_dir)
    environment.pop("ARTHEXIS_DATABASE_PATH", None)
    return subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "reconcile.py"),
            "rehearse",
            str(legacy),
            "--output",
            str(output),
            "--nice",
            "0",
            *extra,
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
