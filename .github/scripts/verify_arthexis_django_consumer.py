"""Synthetic local store, real Arthexis Django app and checked-in consumer hooks."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def command(args, *, cwd, env):
    result = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True, timeout=180
    )
    if result.returncode:
        raise RuntimeError(
            f"isolated command failed ({result.returncode}): {result.stdout[-1500:]}"
        )
    return result.stdout


def initialize(db: Path):
    # Make a valid, empty standalone image as the installer would before
    # applying the Django graph; no implicit creation by the module.
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE fixture_bootstrap (id INTEGER)")
        conn.execute("DROP TABLE fixture_bootstrap")
        conn.commit()
    db.chmod(0o600)


def exercise(
    controller: Path, application: Path, collections: Path, lab: Path, upgrade: bool
):
    lab.mkdir(mode=0o700)
    db = lab / "db.sqlite3"
    backup = lab / "retained.sqlite3"
    lock = lab / "migration.lock"
    lock.touch(mode=0o600)
    initialize(db)
    env = {
        "PATH": f"{controller.parent}:{application.parent}:/usr/bin:/bin",
        "HOME": str(lab),
        "PYTHONDONTWRITEBYTECODE": "1",
        "ANSIBLE_COLLECTIONS_PATH": str(collections),
        "ANSIBLE_LOCAL_TEMP": str(lab / "controller-tmp"),
        "ANSIBLE_REMOTE_TEMP": str(lab / "target-tmp"),
        "ANSIBLE_NOCOLOR": "1",
        "ARTHEXIS_DATA_DIR": str(lab),
        "ARTHEXIS_DATABASE_PATH": str(db),
        "ARTHEXIS_PUBLIC_WEB": "0",
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
    }
    if upgrade:
        # Set up a historical partial graph using Django only in this new
        # fixture; do not copy a user's database.
        command(
            [
                str(application),
                "-c",
                "import django; django.setup(); "
                "from django.db import connection; "
                "from django.db.migrations.executor import MigrationExecutor; "
                "MigrationExecutor(connection).migrate([('annual','0003_revision_polarity')])",
            ],
            cwd=ROOT,
            env=env,
        )
        with closing(sqlite3.connect(db)) as conn:
            conn.execute(
                "INSERT INTO annual_category(name) VALUES ('fixture-preserved')"
            )
            conn.commit()
    before = db.read_bytes()
    shutil.copy2(db, backup)
    backup.chmod(0o600)
    binding = {
        "project_root": str(ROOT),
        "database": str(db),
        "lock": str(lock),
        "backup": str(backup),
        "expected_plan_sha256": "",
        "expected_database_sha256": "",
    }
    output = lab / "result.json"

    def play(hook: Path, register: str, *, check=False):
        path = lab / "play.json"
        output.unlink(missing_ok=True)
        path.write_text(
            json.dumps(
                [
                    {
                        "hosts": "localhost",
                        "gather_facts": False,
                        "connection": "local",
                        "vars": {
                            "ansible_python_interpreter": str(application),
                            "arthexis_django": binding,
                        },
                        "tasks": [
                            {"ansible.builtin.import_tasks": str(hook)},
                            {
                                "ansible.builtin.copy": {
                                    "content": "{{ " + register + " | to_json }}",
                                    "dest": str(output),
                                    "mode": "0600",
                                },
                                "check_mode": False,
                                "no_log": True,
                            },
                        ],
                    }
                ]
            )
        )
        args = [str(controller), "-i", "localhost,", str(path)]
        if check:
            args.append("--check")
        command(args, cwd=lab, env=env)
        return json.loads(output.read_text())

    cut = ROOT / "deployment-labs/django/cut.yml"
    verify = ROOT / "deployment-labs/django/verify.yml"
    planned = play(cut, "arthexis_django_plan", check=True)
    assert planned["state"] == "pending" and planned["pending"] > 0
    assert db.read_bytes() == before and backup.read_bytes() == before
    binding.update(
        expected_plan_sha256=planned["plan_sha256"],
        expected_database_sha256=planned["database_sha256"],
    )
    migrated = play(cut, "arthexis_django_result")
    assert (
        migrated["state"] == "migrated"
        and migrated["changed"]
        and migrated["pending"] == 0
    )
    assert backup.read_bytes() == before
    after = db.read_bytes()
    checked = play(verify, "arthexis_django_verified")
    assert checked["state"] == "ready" and checked["pending"] == 0
    binding.update(
        expected_plan_sha256=checked["plan_sha256"],
        expected_database_sha256=checked["database_sha256"],
    )
    unchanged = play(cut, "arthexis_django_result")
    assert unchanged["state"] == "ready" and not unchanged["changed"]
    assert db.read_bytes() == after and backup.read_bytes() == before
    with closing(sqlite3.connect(db)) as conn:
        # Django uses connection-registered functions in CHECK constraints.
        # Verify them using the actual application backend below, not the
        # controller's bare SQLite connection.
        if upgrade:
            assert conn.execute(
                "SELECT name FROM annual_category WHERE name='fixture-preserved'"
            ).fetchall() == [("fixture-preserved",)]
        else:
            assert conn.execute(
                "SELECT generation FROM base_schemageneration"
            ).fetchone() == (2,)
    command(
        [
            str(application),
            "-c",
            "import django; django.setup(); "
            "from django.db import connection; "
            "from pathlib import Path; "
            "d=connection.settings_dict; d['NAME']=Path(d['NAME']).as_uri()+'?mode=ro'; "
            "d['OPTIONS']={'uri':True}; "
            "c=connection.cursor(); c.execute('PRAGMA quick_check'); assert c.fetchall()==[('ok',)]; "
            "c.execute('PRAGMA foreign_key_check'); assert c.fetchone() is None; connection.close()",
        ],
        cwd=ROOT,
        env=env,
    )
    assert db.read_bytes() == after
    print(
        f"Arthexis Django {'upgrade' if upgrade else 'fresh'}: {planned['pending']} native migrations; verify, backup, no-op passed."
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", type=Path, required=True)
    ap.add_argument("--application", type=Path, required=True)
    ap.add_argument("--collections", type=Path, required=True)
    args = ap.parse_args()
    if os.geteuid() == 0:
        raise SystemExit("fixture must run unprivileged")
    with tempfile.TemporaryDirectory(prefix="arthexis-django-fixture-") as root:
        work = Path(root).resolve()
        for mode in ("fresh", "upgrade"):
            exercise(
                args.controller,
                args.application,
                args.collections,
                work / mode,
                mode == "upgrade",
            )


if __name__ == "__main__":
    main()
