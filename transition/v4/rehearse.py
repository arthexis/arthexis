"""Run from a reviewed checkout with the pinned legacy commit in local Git."""
from pathlib import Path
import os
import subprocess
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
        output = lab / "private"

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
        cmd = [sys.executable, HERE / "import_once.py", source, baseline, output]
        subprocess.run(cmd, check=True)
        assert subprocess.run(cmd, stderr=subprocess.DEVNULL).returncode != 0
        assert (output / "archive.sqlite").stat().st_mode & 0o777 == 0o400
        manage(ROOT, output / "candidate.sqlite", "shell", "-c", "legacy=False\n" + fixture)
        print("Archive restore, import, repeat refusal, permissions, private record, 365 days and both replays passed.")


if __name__ == "__main__":
    run()
