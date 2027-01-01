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
    retained_types = set(new.execute("SELECT app_label,model FROM django_content_type"))
    report = {}
    new.execute("PRAGMA foreign_keys=ON")
    new.execute("BEGIN IMMEDIATE")
    new.execute("PRAGMA defer_foreign_keys=ON")
    for table, columns in tables.items():
        fields = ",".join(f'"{c}"' for c in columns)
        query = f'SELECT {fields} FROM "{table}" ORDER BY 1'
        require(not new.execute(query).fetchone())
        rows = list(old.execute(query))
        archived_grants = 0
        if "permission_id" in columns:
            require(table in ("auth_group_permissions", "auth_user_user_permissions"))
            i = columns.index("permission_id")
            translated = []
            for row in rows:
                key = source[row[i]]
                if key in target:
                    translated.append(row[:i] + (target[key],) + row[i+1:])
                else:
                    # The complete source (including grant identity) is archived.
                    # A missing permission on a retained model is not a retirement.
                    require(key[:2] not in retained_types)
                    archived_grants += 1
            require(len(translated) + archived_grants == len(rows))
            rows = translated
        params = ",".join("?" for _ in columns)
        new.executemany(f'INSERT INTO "{table}" ({fields}) VALUES ({params})', rows)
        require(digest(rows) == digest(new.execute(query)))
        report[table] = {"rows": len(rows), "sha256": digest(rows)}
        if "permission_id" in columns:
            report[table]["archived_retired_grants"] = archived_grants
    require(report["annual_edition"]["rows"] == 365)
    require(not new.execute("PRAGMA foreign_key_check").fetchone())
    new.commit()
    return report


# Never return database-supplied labels. Free-form or newer states become "other".
MAIL = "pending attempting sent accepted expired obsolete uncertain failed"
STATES = {
    "events_eventenvelope": ("delivery_status", "pending dispatching published failed"),
    "workflows_workflowinstance": ("status", "active cancelling cancelled complete failed"),
    "workflows_execution": ("state", "queued claimed dispatching accepted running uncertain succeeded failed cancelled"),
    "demand_issuedrivesourcerequest": ("status", "pending open closed missing"),
    "demand_drivecheckpoint": ("state", "blocked awaiting_continuation completed"),
    "demand_releasetraineffect": ("phase", "merge dispatch deployment"),
    "demand_githubwebhooklifecycle": ("state", "pending configured failed uncertain"),
    "base_administratorsetup": ("state", MAIL),
    "base_mailmessage": ("state", MAIL),
    "base_maildelivery": ("state", MAIL),
    "base_recoverymailrequest": ("state", MAIL),
}


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def inventory(archive, spec, destination):
    """Inspect a closed standalone backup. Return no row contents or identifiers."""
    require(archive.is_file() and not archive.is_symlink())
    require(not any(os.path.lexists(str(archive) + suffix)
                    for suffix in ("-wal", "-shm", "-journal")))
    fingerprint = checksum(archive)
    with reader(archive) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        verify(db, spec["source"])
        # Table names are admitted only after checking the exact schema digest.
        names = db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                           "AND name NOT GLOB 'sqlite_*' ORDER BY name")
        rows = {name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]
                for name, in names}
        states = {}
        for table, (column, labels) in STATES.items():
            allowed = labels.split()
            placeholders = ",".join("?" for _ in allowed)
            query = (f'SELECT CASE WHEN "{column}" IN ({placeholders}) THEN "{column}" '
                     f'ELSE \'other\' END, count(*) FROM "{table}" GROUP BY 1')
            counts = dict(db.execute(query, allowed))
            require(sum(counts.values()) == rows[table])
            states[table] = {column: counts}
        outstanding = {
            "unprocessed_refresh_hints": db.execute(
                "SELECT count(*) FROM demand_githubrefreshhint WHERE processed_at IS NULL"
            ).fetchone()[0],
            "unresolved_drive_attempts": db.execute(
                "SELECT count(*) FROM demand_driveattempt a "
                "WHERE NOT EXISTS (SELECT 1 FROM demand_drivecheckpoint c WHERE c.attempt_id=a.id) "
                "AND NOT EXISTS (SELECT 1 FROM demand_driveabandonment b WHERE b.attempt_id=a.id)"
            ).fetchone()[0],
        }
    require(checksum(archive) == fingerprint)
    manifest = dict(format=1, legacy_revision=spec["revision"], schema_sha256=spec["source"],
                    snapshot_sha256=fingerprint, integrity="ok", foreign_key_errors=0,
                    rows=rows, states=states, outstanding=outstanding)
    path = destination / "manifest.json"
    with path.open("x") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
    return fingerprint


def main(snapshot, baseline, destination, *, inventory_only=False):
    os.umask(0o077)
    spec = json.loads(Path(__file__).with_name("contract.json").read_text())
    destination.mkdir(mode=0o700, exist_ok=False)
    if inventory_only:
        inventory(snapshot, spec, destination)
        return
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
        fingerprint = inventory(archive, spec, destination)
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
        require(checksum(archive) == fingerprint)
        report[archive.name] = fingerprint
        report[candidate.name] = checksum(candidate)
        private = destination / "private-report.json"
        private.write_text(json.dumps(report, indent=2))
        with (destination / "SHA256SUMS").open("x") as sums:
            for path in (archive, destination / "manifest.json", private, candidate):
                sums.write(f"{checksum(path)}  {path.name}\n")
        os.link(candidate, destination / "candidate.sqlite")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 4 and sys.argv[1] == "--inventory":
            main(Path(sys.argv[2]), None, Path(sys.argv[3]), inventory_only=True)
        elif len(sys.argv) == 4 and not sys.argv[1].startswith("-"):
            main(*map(Path, sys.argv[1:]))
        else:
            sys.exit("Expected [--inventory BACKUP | SNAPSHOT BASELINE] NEW_PRIVATE_DIRECTORY")
    except Exception:
        sys.exit("Import refused. Keep writers fenced and review private staging.")
