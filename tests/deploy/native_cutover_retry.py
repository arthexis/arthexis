"""Disposable Ubuntu CI fixture: actual rollback then corrected revision."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("app", "product/deployment/production/activate.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
rev = sys.argv[1]
target = app.ROOT / "releases" / rev / "source"
old = (app.ROOT / "current").resolve()
fixture = (target / "transition/v4/fixture.py").read_text()


def manage(source, *args):
    subprocess.run(["runuser", "-u", "arthexis", "--", "env", "ARTHEXIS_DATA_DIR=/var/lib/arthexis",
                    str(source / ".venv/bin/python"), "manage.py", *args], check=True,
                   cwd=source, stdout=subprocess.DEVNULL)


def edit(source, *, conflict=False):
    arguments = dict(command_id="10000000-0000-4000-8000-000000000002",
                     bitacora="sample", entry="", expected="", review="Cotejo",
                     copy=dict(title="Otro" if conflict else "Personaje",
                               summary="Cronología", published=False))
    calls = [dict(id=1, method="initialize", params={}),
             dict(method="notifications/initialized"),
             dict(id=2, method="tools/call", params=dict(
                 name="arthexis_drive_annual_bitacora_edit", arguments=arguments))]
    raw = "".join(json.dumps(dict(jsonrpc="2.0", **call)) + "\n" for call in calls)
    result = subprocess.run(["runuser", "-u", "ubuntu", "--", "env", "-i", "PATH=/usr/bin:/bin",
                             "GWAY_PROVIDER_PRINCIPAL=" + "a"*24, "GWAY_PROVIDER_SCOPE=execute",
                             app.registration(source)["executable"]], input=raw,
                            capture_output=True, text=True, check=True, timeout=20)
    reply = json.loads(result.stdout.splitlines()[-1])["result"]
    assert reply["isError"] is conflict, reply
    if not conflict:
        assert reply["structuredContent"]["receipt"] == 1
        return reply["structuredContent"]


os.umask(0o077)
manage(old, "migrate", "--noinput")
manage(old, "seed_annual")
manage(old, "seed_bitacoras")
manage(old, "shell", "-c", "legacy=True\n" + fixture.split("second = call(")[0])
app.atomic_file(app.MANIFEST, json.dumps(app.registration(old)).encode())
app.run("systemctl", "start", app.SERVICE)
app.ready(old)
app.run("systemctl", "enable", "--now", app.DRIVE)
edit(old)  # Discard the first successful response before fencing.
app.DB.chmod(0o644)
point = app.point
# Stage a distinct failed revision using the exact same trusted synthetic
# source. A corrected revision must be admitted through the real installer.
failed_revision = "b" * 40
assert failed_revision != rev and failed_revision != old.parent.name
failed_parent = target.parent.with_name(failed_revision)
target.parent.rename(failed_parent)
failed_target = failed_parent / "source"
(failed_parent / ".complete").write_text(failed_revision + "\n")
host = subprocess.check_output(["hostname", "-s"], text=True).strip()


def fail_after_selection(selected):
    point(selected)
    if str(selected) == str(failed_target):
        raise RuntimeError("injected pointer failure")


prepare = app.run_preparation
residuals = []


def challenge_reservation(target, image, custody, digest):
    # Real systemd fixture: try to start the old web service during the
    # conversion and attempt an independent SQLite write transaction.
    assert (app.ROOT / ".writer-fence").is_file()
    app.run("systemctl", "start", app.SERVICE)
    assert not app.enabled(app.SERVICE, "is-active")
    probe = subprocess.run(
        ["runuser", "-u", "arthexis", "--", str(old / ".venv/bin/python"), "-c",
         "import sqlite3,sys; c=sqlite3.connect(sys.argv[1],timeout=0); "
         "c.execute('BEGIN IMMEDIATE'); c.rollback()", str(app.DB)],
        capture_output=True, timeout=10,
    )
    assert probe.returncode != 0 and b"database is locked" in probe.stderr
    prepare(target, image, custody, digest)
    # Reproduce the production teardown window without touching the live DB:
    # the manager completed preparation, but a service-account process is
    # still briefly observable. The cutover must wait, not ignore it.
    residual = subprocess.Popen(
        ["runuser", "-u", "arthexis", "--", "/bin/sh", "-c",
         "printf 'ready\\n'; exec sleep 3"],
        stdout=subprocess.PIPE, text=True,
    )
    residuals.append(residual)
    assert residual.stdout.readline() == "ready\n"
    try:
        app.require_stopped_writers()
    except app.CutoverBlocked as error:
        assert error.code == "service_account_process_present"
    else:
        raise AssertionError("residual process not observed")


with patch.object(app, "point", fail_after_selection), patch.object(
        app, "run_preparation", challenge_reservation), patch.object(
        app.sys, "argv", ["activate.py", failed_revision, host]):
    try:
        app.main()
    except RuntimeError as error:
        if str(error) != "injected pointer failure":
            raise
    else:
        raise AssertionError("missing interruption")
for residual in residuals:
    assert residual.wait(timeout=10) == 0
    residual.stdout.close()
assert len(residuals) == 1
app.ready(old)
assert app.enabled(app.DRIVE, "is-active")
assert json.loads(app.MANIFEST.read_bytes()) == app.registration(old)
assert app.generation(app.DB) == 2
original = edit(old)
edit(old, conflict=True)
assert not (app.ROOT / ".activation-pending").exists()
assert not (app.ROOT / ".writer-fence").exists()
# The first activation ran inside this fixture process, not a short-lived
# installer. Verify its SQLite helper explicitly closed any live handles.
live_identity = app.DB.stat()
for fd in Path("/proc/self/fd").iterdir():
    try:
        assert not os.path.samestat(fd.stat(), live_identity)
    except FileNotFoundError:
        continue

# Keep real prior custody and rollback evidence in place. The reviewed
# recovery path must take a new backup without modifying the retained one.
prior_image = app.BACKUPS / "transition-v4/before.sqlite"
before_digest = app.fingerprint(prior_image)
assert json.loads((app.ROOT / ".activation-diagnostic.json").read_bytes())["revision"] == failed_revision
acquired = Path("/root/acquired")
failed_target.rename(acquired)
(acquired / ".venv").rename("/root/previous-venv")
(acquired / ".public-static").rename("/root/previous-static")
host = subprocess.check_output(["hostname", "-s"], text=True).strip()
result = subprocess.run([acquired / "deploy.sh", "install-local", rev, host],
                        capture_output=True, text=True)
# This fixture contains only synthetic data. Preserve the normal CI diagnostic.
print(result.stdout, result.stderr)
result.check_returncode()
if (acquired / "bootstrap/prepare-production-bundle.sh").is_file():
    assert "using bundled wheels temporarily" not in result.stderr
    assert "Ansible controller: compatible installed environment" in result.stderr
assert app.generation(app.DB) == 4
assert not (app.ROOT / ".writer-fence").exists()
assert app.fingerprint(prior_image) == before_digest
assert (app.BACKUPS / ("transition-v4-retry-" + rev) / "custody/pre-4.0/prepared.json").is_file()
assert not app.enabled(app.DRIVE, "is-enabled")
assert not app.enabled(app.DRIVE, "is-active")
assert app.enabled(app.PUBLIC, "is-active")
assert edit(target) == original
edit(target, conflict=True)
manage(target, "shell", "-c", "legacy=False\n" + fixture)
app.handoff(rev)
assert json.loads(app.MANIFEST.read_bytes()) == app.registration(target)

# Exercise a normal 4.x upgrade through the same local deploy command,
# without touching the retained legacy custody. The installed stock Ubuntu
# controller and new shared lifecycle must both be used on the next release.
ordinary = "c" * 40
assert ordinary not in (rev, failed_revision, old.parent.name)
(acquired / "bundle/revision").write_text(ordinary + "\n")
previous_custody = app.fingerprint(prior_image)
result = subprocess.run([acquired / "deploy.sh", "install-local", ordinary, host],
                        capture_output=True, text=True, timeout=600)
print(result.stdout, result.stderr)
result.check_returncode()
assert "Ansible controller: compatible installed environment" in result.stderr
ordinary_target = app.ROOT / "releases" / ordinary / "source"
app.ready(ordinary_target)
assert (app.ROOT / "current").resolve() == ordinary_target
assert not (app.ROOT / ".activation-pending").exists()
assert not (app.ROOT / ".writer-fence").exists()
assert app.generation(app.DB) == 4
assert app.enabled(app.PUBLIC, "is-active")
assert json.loads(app.MANIFEST.read_bytes()) == app.registration(ordinary_target)
assert edit(ordinary_target) == original
edit(ordinary_target, conflict=True)
assert app.fingerprint(prior_image) == previous_custody
ordinary_evidence = list(app.BACKUPS.glob(ordinary + "-*/activated.json"))
assert len(ordinary_evidence) == 1
ordinary_backup = ordinary_evidence[0].parent / "before.sqlite3"
app.checked_db(ordinary_backup)
assert app.generation(ordinary_backup) == 4
assert str(ordinary_backup) in ordinary_evidence[0].read_text()
assert not list(app.DATA.glob(".ordinary-candidate-*"))

record = json.loads(ordinary_evidence[0].read_text().splitlines()[0])
assert record["controller"]["source"] == "installed"
assert record["controller"]["core"] == subprocess.check_output(
    ["/usr/bin/python3", "-I", "-B", "-c", "import ansible; print(ansible.__version__)"],
    text=True,
).strip()
for name in ("migration-plan.json", "migration-applied.json", "migration-verified.json"):
    assert (ordinary_evidence[0].parent / name).is_file()
assert json.loads((ordinary_evidence[0].parent / "migration-verified.json").read_text())["pending"] == 0
