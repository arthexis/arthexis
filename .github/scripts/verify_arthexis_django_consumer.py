"""Synthetic local store, real Arthexis Django app and checked-in consumer hooks."""

import argparse
import http.client
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import time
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


def verify_entrypoints(release: Path, lab: Path, env: dict[str, str]) -> None:
    """Run committed service commands against the private migrated fixture."""
    import yaml
    assert not (release / "transition").exists()
    assert not (release / "bin/arthexis-drive").exists()
    assert {p.name for p in (release / "apps").iterdir() if p.is_dir() and not p.name.startswith("_")} == {
        "annual", "base", "governance"
    }

    entrypoints = {
        "arthexis.service": "arthexis-web 8888",
        "arthexis-mail.service": "arthexis-mail",
        "arthexis-publications@.service": "arthexis-publications",
    }
    declaration = yaml.safe_load((ROOT / "ansible/release.yml").read_text())
    expected = set()
    for unit, command_line in entrypoints.items():
        unit_text = (ROOT / "ansible/assets/systemd" / unit).read_text()
        assert (
            f"ExecStart=/opt/arthexis/current/bin/{command_line}"
            in unit_text.splitlines()
        )
        name = command_line.split()[0]
        expected.update(f"{link}/bin/{name}" for link in ("current", "previous"))
        assert os.access(ROOT / "bin" / name, os.X_OK)
    assert set(declaration["entrypoints"]) == expected

    # The staged release contains the product entrypoints, static assets and
    # its own native Ansible-created virtual environment, not a second copy.
    assert (release / ".venv/bin/python").is_file()
    assert (release / ".public-static/admin/css/base.css").is_file()
    assert not (release / ".git").exists()
    isolated = dict(
        env, ARTHEXIS_ALLOWED_HOSTS="127.0.0.1", ARTHEXIS_MAIL_PROVIDER_MODE="gway"
    )
    db = Path(env["ARTHEXIS_DATABASE_PATH"])
    before = db.read_bytes()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    # A loopback-only real Daphne process; no host systemd or public listener.
    with (lab / "web.log").open("wb") as log:
        web = subprocess.Popen(
            [str(release / "bin/arthexis-web"), str(port)],
            cwd=lab,
            env=isolated,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                assert web.poll() is None, "web entrypoint exited before readiness"
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                    try:
                        conn.request("GET", "/health/")
                        response = conn.getresponse()
                        if response.status == 200 and json.loads(response.read()) == {
                            "status": "ok"
                        }:
                            break
                    finally:
                        conn.close()
                except (OSError, http.client.HTTPException, ValueError):
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("web entrypoint readiness timeout")
        finally:
            if web.poll() is None:
                web.terminate()
            try:
                web.wait(timeout=10)
            except subprocess.TimeoutExpired:
                web.kill()
                web.wait(timeout=5)
                raise AssertionError("web entrypoint failed graceful stop") from None
    # The actual mail worker drains an empty synthetic store. No relay, mail
    # credentials or pending intentions exist in this fixture.
    command([str(release / "bin/arthexis-mail")], cwd=lab, env=isolated)
    assert db.read_bytes() == before
    # The socket-activated production provider must deny clone-local execution.
    # Do not fake node authority or weaken its peer/installation checks to test it.
    publications = subprocess.run(
        [str(release / "bin/arthexis-publications")],
        cwd=lab,
        env=isolated,
        input="",
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert publications.returncode != 0 and not publications.stdout
    assert db.read_bytes() == before
    print(
        "Arthexis entrypoints: web ready/stopped; mail idle; Publications rejected outside installed context."
    )


def rehearse_interruption(application, lab, source, env, db, backup, before):
    """Crash an uncommitted writer on a disposable copy, then restore separately."""
    interrupted = lab / "interrupted.sqlite3"
    interrupted.write_bytes(db.read_bytes())
    crash = subprocess.run(
        [str(application), "-c",
         "import os, sqlite3, sys; c=sqlite3.connect(sys.argv[1]); "
         "c.execute('PRAGMA cache_size=1'); c.execute('BEGIN IMMEDIATE'); "
         "c.execute('CREATE TABLE incomplete_activation (payload BLOB)'); "
         "c.execute('INSERT INTO incomplete_activation VALUES (zeroblob(65536))'); "
         "os._exit(73)", str(interrupted)],
        cwd=source, env=env, timeout=30, check=False,
    )
    assert crash.returncode == 73
    with closing(sqlite3.connect(interrupted)) as recovered:
        assert not recovered.execute(
            "SELECT 1 FROM sqlite_master WHERE name='incomplete_activation'"
        ).fetchone()
        assert recovered.execute("SELECT generation FROM base_schemageneration").fetchall() == [(4,)]
        assert not recovered.execute("PRAGMA foreign_key_check").fetchone()
    restored = lab / "before-activation.sqlite3"
    with restored.open("xb") as target:
        target.write(backup.read_bytes())
    assert restored.read_bytes() == before
    command(
        [str(application), "-c",
         "import django; django.setup(); from django.db import connection; "
         "c=connection.cursor(); c.execute('PRAGMA integrity_check'); assert c.fetchall()==[('ok',)]; "
         "c.execute('PRAGMA foreign_key_check'); assert c.fetchone() is None"],
        cwd=source, env={**env, "ARTHEXIS_DATABASE_PATH": str(restored)},
    )
    assert restored.read_bytes() == before
    print("Interrupted SQLite transaction rolled back and separate before-image restored.")


def exercise(
    controller: Path,
    application: Path,
    collections: Path,
    lab: Path,
    upgrade: bool,
    source: Path,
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
        "ANSIBLE_COLLECTIONS_SCAN_SYS_PATH": "false",
        "ANSIBLE_LOCAL_TEMP": str(lab / "controller-tmp"),
        "ANSIBLE_REMOTE_TEMP": str(lab / "target-tmp"),
        "ANSIBLE_NOCOLOR": "1",
        "ARTHEXIS_DATA_DIR": str(lab),
        "ARTHEXIS_DATABASE_PATH": str(db),
        "ARTHEXIS_PUBLIC_WEB": "0",
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
    }
    if upgrade:
        # Set up a partial 4.0 graph using Django only in this new
        # fixture; do not copy a user's database.
        command(
            [
                str(application),
                "-c",
                "import django; django.setup(); "
                "from django.db import connection; "
                "from django.db.migrations.executor import MigrationExecutor; "
                "MigrationExecutor(connection).migrate([('annual','0001_initial')])",
            ],
            cwd=source,
            env=env,
        )
        with closing(sqlite3.connect(db)) as conn:
            conn.execute(
                "INSERT INTO annual_category(name) VALUES ('fixture-preserved')"
            )
            conn.commit()
    before = db.read_bytes()
    binding = {
        "project_root": str(source),
        "custody": str(lab),
        "database": str(db),
        "lock": str(lock),
        "backup": str(backup),
        "expected_plan_sha256": "",
        "expected_database_sha256": "",
        "before_image_sha256": "",
    }
    output = lab / "result.json"

    def play(hook: Path, register: str, *, check=False, run_env=None):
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
                            *([{"ansible.builtin.import_tasks": str(hook.with_name("verify_backup.yml"))}]
                              if hook.name == "prepare.yml" else []),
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
        args = [str(controller), "-I", "-B", "-m", "ansible.cli.playbook", "-i", "localhost,", str(path)]
        if check:
            args.append("--check")
        command(args, cwd=lab, env=run_env or env)
        return json.loads(output.read_text())

    cut = ROOT / "deployment-labs/django/cut.yml"
    verify = ROOT / "deployment-labs/django/verify.yml"
    planned = play(cut, "arthexis_django_plan", check=True)
    assert planned["state"] == "pending" and planned["pending"] > 0
    assert db.read_bytes() == before and not backup.exists()
    binding.update(
        expected_plan_sha256=planned["plan_sha256"],
        expected_database_sha256=planned["database_sha256"],
        before_image_sha256=planned["database_sha256"],
    )
    snapshot = ROOT / "deployment-labs/django/backup.yml"
    verify_snapshot = ROOT / "deployment-labs/django/verify_backup.yml"
    predicted = play(snapshot, "arthexis_snapshot", check=True)
    assert predicted["changed"] and not backup.exists()
    captured = play(snapshot, "arthexis_snapshot")
    assert captured["changed"] and captured["state"] == "backup_verified"
    assert captured["backup_sha256"] == binding["before_image_sha256"]
    assert backup.read_bytes() == before
    assert backup.stat().st_mode & 0o777 == 0o600
    assert not play(snapshot, "arthexis_snapshot")["changed"]
    # A partially applied graph is a synthetic upgrade fixture only. Production
    # selection requires a complete generation marker, so exercise it separately.
    if not upgrade:
        prepared = play(ROOT / "deployment-labs/django/prepare.yml", "arthexis_preparation",
                        run_env=env)
        assert prepared["stdout"] == "fresh" and not prepared["changed"]
        assert not (lab / "pre-4.0").exists()
    migrated = play(cut, "arthexis_django_result")
    assert (
        migrated["state"] == "migrated"
        and migrated["changed"]
        and migrated["pending"] == 0
    )
    assert backup.read_bytes() == before
    after = db.read_bytes()
    rehearse_interruption(application, lab, source, env, db, backup, before)
    assert db.read_bytes() == after
    retained = play(verify_snapshot, "arthexis_snapshot_verified")
    assert retained["backup_sha256"] == binding["before_image_sha256"]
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
            ).fetchone() == (4,)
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
        cwd=source,
        env=env,
    )
    assert db.read_bytes() == after
    print(
        f"Arthexis Django {'upgrade' if upgrade else 'fresh'}: {planned['pending']} native migrations; verify, backup, no-op passed."
    )
    # Run the actual product seed with public-web content enabled, but no
    # credential, external relay, production configuration or live database.
    seed_env = {
        **env,
        "ARTHEXIS_PUBLIC_WEB": "1",
        "ARTHEXIS_SECRET_KEY": secrets.token_urlsafe(32),
    }
    seed = ROOT / "deployment-labs/django/seed.yml"
    preview = play(seed, "arthexis_seed", check=True, run_env=seed_env)
    assert preview["skipped"] and db.read_bytes() == after
    assert play(seed, "arthexis_seed", run_env=seed_env)["rc"] == 0
    query = [
        str(application),
        "-c",
        "import json,django; django.setup(); "
        "from apps.annual.models import Article,Bitacora,BitacoraEntry,Edition; "
        "from django.contrib.auth import get_user_model; "
        "print(json.dumps([Article.objects.count(),Bitacora.objects.count(),"
        "BitacoraEntry.objects.count(),Edition.objects.count(),get_user_model().objects.count()]))",
    ]
    counts = json.loads(command(query, cwd=source, env=seed_env))
    assert counts[0] > 1000 and counts[1] > 0 and counts[2] > counts[1]
    assert counts[3:] == [365, 0]
    # Simulate a legitimate operator edit after seed on a disposable entry.
    command(
        [
            str(application),
            "-c",
            "import django; django.setup(); from apps.annual.models import Bitacora; "
            "row=Bitacora.objects.order_by('pk').first(); "
            "row.summary='fixture-editor-preserved'; row.save(update_fields=['summary'])",
        ],
        cwd=source,
        env=seed_env,
    )
    seeded = db.read_bytes()
    assert play(seed, "arthexis_seed", run_env=seed_env)["rc"] == 0
    assert json.loads(command(query, cwd=source, env=seed_env)) == counts
    command(
        [
            str(application),
            "-c",
            "import django; django.setup(); from apps.annual.models import Bitacora; "
            "assert Bitacora.objects.order_by('pk').first().summary=='fixture-editor-preserved'",
        ],
        cwd=source,
        env=seed_env,
    )
    post_seed = play(verify, "arthexis_django_verified", run_env=seed_env)
    assert post_seed["state"] == "ready" and post_seed["pending"] == 0
    assert db.read_bytes() == seeded and backup.read_bytes() == before
    print(
        f"Arthexis seed {'upgrade' if upgrade else 'fresh'}: {counts[:4]}, editor preserved, repeat byte-no-op."
    )
    if not upgrade:
        verify_entrypoints(source, lab, env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", type=Path, required=True)
    ap.add_argument("--application", type=Path, required=True)
    ap.add_argument("--collections", type=Path, required=True)
    ap.add_argument("--source", type=Path, required=True)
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
                args.source,
            )


if __name__ == "__main__":
    main()
