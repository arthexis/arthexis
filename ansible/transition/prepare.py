"""Select a migration path from the controller's standalone, fenced before-image."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def require(ok):
    if not ok:
        raise ValueError("Transition precondition failed")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def classify(snapshot, expected):
    require(snapshot.is_absolute() and snapshot.resolve(strict=True) == snapshot)
    require(snapshot.is_file() and snapshot.stat().st_size >= 512)
    require(not any(os.path.lexists(str(snapshot) + suffix)
                    for suffix in ("-wal", "-shm", "-journal")))
    require(checksum(snapshot) == expected)
    with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        if not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            return "fresh"
        rows = db.execute("SELECT generation FROM base_schemageneration").fetchall()
        require(rows in ([(2,)], [(4,)]))
        if rows == [(4,)]:
            require(db.execute("SELECT count(*) FROM django_migrations WHERE app IN "
                               "('annual','base','governance') AND name='0001_initial'").fetchone() == (3,))
            require(not db.execute("SELECT 1 FROM django_migrations WHERE app='demand'").fetchone())
            return "current"
        return "legacy"


def prepare(snapshot, expected, custody):
    os.umask(0o077)
    route = classify(snapshot, expected)
    if route != "legacy":
        return route
    require(custody.is_absolute() and custody.resolve(strict=True) == custody)
    require(custody.is_dir() and custody.stat().st_uid == os.geteuid())
    require(custody.stat().st_mode & 0o077 == 0)
    # Stable installation-wide reservation. Never remove on error, retry or rollback.
    attempt = custody / "pre-4.0"
    attempt.mkdir(mode=0o700)
    sync(custody)
    with (attempt / "before.sha256").open("x") as stream:
        stream.write(expected + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    sync(attempt)
    kit = ROOT / "transition/v4"
    pins = json.loads(Path(__file__).with_name("kit.json").read_text())
    for name in ("import_once.py", "contract.json"):
        require(checksum(kit / name) == pins[name])
    baseline = attempt / "baseline.sqlite"
    output = attempt / "verified"
    env = {"PATH": "/usr/bin:/bin", "ARTHEXIS_DATABASE_PATH": str(baseline),
           "ARTHEXIS_DATA_DIR": str(attempt), "PYTHONDONTWRITEBYTECODE": "1"}
    for args in ([ROOT / "manage.py", "migrate", "--noinput"],
                 [kit / "import_once.py", snapshot, baseline, output]):
        subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=480)
    require(checksum(snapshot) == expected)
    files = ("archive.sqlite", "manifest.json", "private-report.json", "candidate.sqlite")
    hashes = {name: checksum(output / name) for name in files}
    sums = output / "SHA256SUMS"
    require(sums.read_text() == "".join(f"{hashes[n]}  {n}\n" for n in files))
    manifest = json.loads((output / "manifest.json").read_text())
    require(manifest["snapshot_sha256"] == hashes["archive.sqlite"])
    require(classify(output / "candidate.sqlite", hashes["candidate.sqlite"]) == "current")
    for name in (*files, "SHA256SUMS"):
        sync(output / name)
    sync(output)
    # Publish only a preparation receipt. Writer reopening belongs to the controller.
    with (attempt / "prepared.json").open("x") as stream:
        json.dump({"before": expected, "verified": hashes}, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    sync(attempt)
    return "prepared"


if __name__ == "__main__":
    try:
        print(prepare(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
    except Exception:
        sys.exit("Store preparation refused. Preserve before-image and reconcile the attempt.")
