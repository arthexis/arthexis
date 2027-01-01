"""The ordinary 4.x adapter uses a private candidate and shared lifecycle."""
import importlib.util
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "ordinary_activation", Path(__file__).parents[2] / "deployment/production/activate.py"
)
app = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(app)


@pytest.fixture
def ordinary(tmp_path, monkeypatch):
    root, data, backups = (tmp_path / name for name in ("root", "data", "backups"))
    for directory in (root, data, backups):
        directory.mkdir(mode=0o700)
    revision = "a" * 40
    old = root / "releases" / ("b" * 40) / "source"
    target = root / "releases" / revision / "source"
    old.mkdir(parents=True)
    target.mkdir(parents=True)
    (root / "current").symlink_to(old)
    db = data / "db.sqlite3"
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE base_schemageneration(generation INTEGER)")
        conn.execute("INSERT INTO base_schemageneration VALUES(4)")
        conn.execute("CREATE TABLE example(value INTEGER)")
        conn.execute("INSERT INTO example VALUES(1)")
        conn.commit()
    db.chmod(0o600)
    original = db.read_bytes()
    monkeypatch.setattr(app, "ROOT", root)
    monkeypatch.setattr(app, "DATA", data)
    monkeypatch.setattr(app, "BACKUPS", backups)
    monkeypatch.setattr(app, "DB", db)
    import pwd

    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    monkeypatch.setattr(app.shutil, "chown", lambda *a, **k: None)
    monkeypatch.setattr(app, "run", lambda *a: None)
    monkeypatch.setattr(app, "ready", lambda *a: None)
    monkeypatch.setattr(app, "wait_stopped_writers", lambda: None)
    monkeypatch.setattr(app.observation_api.WriterObservation, "wait", lambda *a: None)
    monkeypatch.setattr(app.reservation_api.SQLiteReservation, "no_foreign_handles", lambda *a: None)
    commands = []

    # The source lock is held in this process; the fixture must never open a
    # second live descriptor, even in its assertion.
    def migrate_candidate(source, command, *, data_dir):
        assert source == target and data_dir != data
        assert (root / ".writer-fence").exists()
        commands.append(command)
        with closing(sqlite3.connect(data_dir / db.name)) as conn:
            if command == ["migrate", "--noinput"]:
                conn.execute("UPDATE example SET value=4")
                conn.commit()

    monkeypatch.setattr(app, "migrate", migrate_candidate)
    return root, data, backups, revision, old, target, db, original, commands


def test_ordinary_activation_runs_native_graph_in_private_candidate(ordinary):
    root, data, backups, revision, old, target, db, original, commands = ordinary
    app.activate_current(revision, target, str(old))
    assert commands == [["migrate", "--noinput", "--plan"], ["migrate", "--noinput"],
                        ["seed"], ["migrate", "--check"]]
    assert (root / "current").resolve() == target
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT value FROM example").fetchone() == (4,)
    receipt, = backups.glob(revision + "-*/activated.json")
    assert (receipt.parent / "before.sqlite3").read_bytes() == original
    assert not list(data.glob(".ordinary-candidate-*"))


def test_ordinary_migration_failure_never_changes_live_store(ordinary, monkeypatch):
    root, data, backups, revision, old, target, db, original, commands = ordinary

    def fail(*args, **kwargs):
        raise RuntimeError("native migration failed")

    monkeypatch.setattr(app, "migrate", fail)
    with pytest.raises(RuntimeError, match="native migration failed"):
        app.activate_current(revision, target, str(old))
    assert db.read_bytes() == original
    assert (root / "current").resolve() == old
    assert not (root / ".writer-fence").exists()
    assert len(list(backups.glob(revision + "-*/rolled-back.json"))) == 1


def test_ordinary_health_failure_does_not_restore_after_writer_reopen(ordinary, monkeypatch):
    root, data, backups, revision, old, target, db, original, commands = ordinary

    def fail(*args):
        raise RuntimeError("health failed")

    monkeypatch.setattr(app, "ready", fail)
    with pytest.raises(RuntimeError, match="health failed"):
        app.activate_current(revision, target, str(old))
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT value FROM example").fetchone() == (4,)
    assert (root / "current").resolve() == target
    assert (root / ".writer-fence").exists()
    assert (root / ".activation-pending").exists()
    assert len(list(backups.glob(revision + "-*/before.sqlite3"))) == 1
