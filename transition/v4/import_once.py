"""Offline import of a fenced 2.0.15 snapshot into a pristine 4.0 baseline."""
from contextlib import closing
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from django.db.backends.sqlite3._functions import register


def require(ok):
    if not ok:
        raise ValueError("Cutover check failed")


def digest(rows):
    h = sha256()
    for row in rows:
        h.update(json.dumps(row, separators=(",", ":")).encode() + b"\n")
    return h.hexdigest()


def schema(db):
    return digest(list(db.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name")) +
                  list(db.execute("SELECT app,name FROM django_migrations ORDER BY app,name")))


def verify(db, pin):
    register(db)
    require(schema(db) == pin)
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
    require(not db.execute("PRAGMA foreign_key_check").fetchone())


def reader(path):
    return closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True))


def permissions(db):
    return {row[0]: row[1:] for row in db.execute(
        "SELECT p.id,c.app_label,c.model,p.codename FROM auth_permission p "
        "JOIN django_content_type c ON p.content_type_id=c.id")}


def copy_rows(old, new, tables):
    source = permissions(old)
    target = {key: pk for pk, key in permissions(new).items()}
    report = {}
    new.execute("PRAGMA foreign_keys=ON")
    new.execute("BEGIN IMMEDIATE")
    new.execute("PRAGMA defer_foreign_keys=ON")
    for table, columns in tables.items():
        fields = ",".join(f'"{c}"' for c in columns)
        query = f'SELECT {fields} FROM "{table}" ORDER BY 1'
        require(not new.execute(query).fetchone())
        rows = list(old.execute(query))
        if "permission_id" in columns:
            i = columns.index("permission_id")
            rows = [r[:i] + (target[source[r[i]]],) + r[i+1:] for r in rows]
        params = ",".join("?" for _ in columns)
        new.executemany(f'INSERT INTO "{table}" ({fields}) VALUES ({params})', rows)
        require(digest(rows) == digest(new.execute(query)))
        report[table] = {"rows": len(rows), "sha256": digest(rows)}
    require(report["annual_edition"]["rows"] == 365)
    require(not new.execute("PRAGMA foreign_key_check").fetchone())
    new.commit()
    return report


def main(snapshot, baseline, destination):
    os.umask(0o077)
    spec = json.loads(Path(__file__).with_name("contract.json").read_text())
    destination.mkdir(mode=0o700, exist_ok=False)
    archive = destination / "archive.sqlite"
    with TemporaryDirectory(dir=destination) as staging:
        restored = Path(staging) / "restore.sqlite"
        candidate = Path(staging) / "candidate.sqlite"
        with reader(snapshot) as old, closing(sqlite3.connect(archive)) as backup:
            old.execute("BEGIN")
            verify(old, spec["source"])
            old.backup(backup)
            verify(backup, spec["source"])
            with closing(sqlite3.connect(restored)) as rehearsal:
                backup.backup(rehearsal)
                verify(rehearsal, spec["source"])
                require(digest(old.iterdump()) == digest(rehearsal.iterdump()))
        archive.chmod(0o400)
        with reader(baseline) as empty, closing(sqlite3.connect(candidate)) as new:
            verify(empty, spec["target"])
            require(empty.execute("SELECT generation FROM base_schemageneration").fetchall() == [(4,)])
            for table in ("django_session", "django_admin_log", "governance_browserpairing"):
                require(not empty.execute(f"SELECT 1 FROM {table}").fetchone())
            empty.backup(new)
            register(new)
            with reader(restored) as history:
                report = copy_rows(history, new, spec["tables"])
            verify(new, spec["target"])
        for path in (archive, candidate):
            with path.open("rb") as stream:
                report[path.name] = file_digest(stream, "sha256").hexdigest()
        (destination / "private-report.json").write_text(json.dumps(report, indent=2))
        os.link(candidate, destination / "candidate.sqlite")


if __name__ == "__main__":
    try:
        main(*map(Path, sys.argv[1:]))
    except Exception:
        sys.exit("Import refused. Keep writers fenced and review private staging.")
