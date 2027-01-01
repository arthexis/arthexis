"""Run from a reviewed checkout with the pinned legacy commit in local Git."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sqlite3
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PIN = "c4331a80ca0bbc2229beb9a54f763d542f311873"


def run():
    with tempfile.TemporaryDirectory() as directory:
        lab = Path(directory)
        old = lab / "old"
        old.mkdir()
        archive = lab / "source.tar"
        subprocess.run(["git", "archive", "-o", archive, PIN], cwd=ROOT, check=True)
        subprocess.run(["tar", "-xf", archive, "-C", old], check=True)
        source = lab / "source.sqlite"
        baseline = lab / "blank.sqlite"
        output = lab / "pre-4.0/verified"

        def manage(root, db, *args):
            subprocess.run([sys.executable, "manage.py", *args], cwd=root, check=True,
                           env={"PATH": os.environ["PATH"], "ARTHEXIS_DATABASE_PATH": str(db)},
                           stdout=subprocess.DEVNULL)

        manage(old, source, "migrate", "--noinput")
        manage(old, source, "seed_annual")
        manage(old, source, "seed_bitacoras")
        fixture = (HERE / "fixture.py").read_text()
        manage(old, source, "shell", "-c", "legacy=True\n" + fixture)
        manage(ROOT, baseline, "migrate", "--noinput")
        def deploy(image, custody=lab, expected=None):
            fingerprint = expected or hashlib.sha256(image.read_bytes()).hexdigest()
            return subprocess.run([ROOT / "deploy.sh", "prepare-store", image, fingerprint, custody],
                                  cwd=lab, capture_output=True, text=True, timeout=120,
                                  env={"PATH": str(Path(sys.executable).parent) + ":/usr/bin:/bin"})

        empty = lab / "bootstrap.sqlite"
        with sqlite3.connect(empty) as db:
            db.execute("VACUUM")
        assert deploy(empty).stdout == "fresh\n"
        assert deploy(baseline).stdout == "current\n"
        assert deploy(source, expected="0"*64).returncode != 0
        assert not output.parent.exists()
        bad = lab / "unknown.sqlite"
        shutil.copyfile(source, bad)
        with sqlite3.connect(bad) as db:
            db.execute("CREATE TABLE unexpected (id INTEGER)")
        failed = lab / "failed"
        failed.mkdir(mode=0o700)
        assert deploy(bad, failed).returncode != 0
        assert not (failed / "pre-4.0/prepared.json").exists()
        assert deploy(source, failed).returncode != 0
        before_source = source.read_bytes()
        result = deploy(source)
        assert result.returncode == 0 and result.stdout == "prepared\n", result.stderr
        assert source.read_bytes() == before_source
        assert deploy(source).returncode != 0
        receipt = json.loads((output.parent / "prepared.json").read_text())
        assert receipt["before"] == hashlib.sha256(before_source).hexdigest()
        assert deploy(output / "candidate.sqlite").stdout == "current\n"
        assert receipt["verified"]["candidate.sqlite"] == hashlib.sha256(
            (output / "candidate.sqlite").read_bytes()).hexdigest()
        print("Automatic fresh/current/legacy selection, mismatch refusal and retry fence passed.")
        assert (output / "archive.sqlite").stat().st_mode & 0o777 == 0o400
        archive_file = output / "archive.sqlite"
        manifest = output / "manifest.json"
        report = json.loads(manifest.read_text())
        assert len(report["rows"]) == 160
        assert report["rows"]["events_eventenvelope"] == 3
        assert report["states"]["events_eventenvelope"]["delivery_status"] == {"pending": 2, "other": 1}
        assert "private-" not in manifest.read_text()
        assert report["snapshot_sha256"] == hashlib.sha256(archive_file.read_bytes()).hexdigest()
        assert manifest.stat().st_mode & 0o777 == 0o600
        assert output.stat().st_mode & 0o777 == 0o700
        inspect = [sys.executable, HERE / "import_once.py", "--inventory"]
        before = archive_file.read_bytes()
        subprocess.run([*inspect, archive_file, lab / "review"], check=True)
        assert (lab / "review/manifest.json").read_bytes() == manifest.read_bytes()
        assert archive_file.read_bytes() == before
        assert subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=output,
                              stdout=subprocess.DEVNULL).returncode == 0
        incomplete = lab / "incomplete.sqlite"
        incomplete.write_bytes(before)
        Path(str(incomplete) + "-wal").touch()
        for i, invalid in enumerate((baseline, incomplete, lab / "missing.sqlite")):
            rejected = lab / f"refused-{i}"
            result = subprocess.run([*inspect, invalid, rejected], capture_output=True)
            assert result.returncode != 0 and not (rejected / "manifest.json").exists()
            assert b"private-" not in result.stderr and not result.stdout
        assert not (lab / "missing.sqlite").exists()
        print("P1 verified 160 table counts, redaction, checksums, access modes and read-only replay.")
        manage(ROOT, output / "candidate.sqlite", "shell", "-c", "legacy=False\n" + fixture)
        print("Archive restore, import, repeat refusal, permissions, private record, 365 days and both replays passed.")


if __name__ == "__main__":
    run()
