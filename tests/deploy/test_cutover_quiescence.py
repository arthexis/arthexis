"""Quiescence evidence and diagnostics, with synthetic proc and cgroup trees."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "local_activation", Path(__file__).parents[2] / "deployment/production/activate.py"
)
activation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(activation)


@pytest.fixture
def fence(tmp_path, monkeypatch):
    proc = tmp_path / "proc"
    cgroups = tmp_path / "cgroups"
    proc.mkdir()
    cgroups.mkdir()
    (cgroups / "cgroup.controllers").touch()
    monkeypatch.setattr(activation, "PROC_ROOT", proc)
    monkeypatch.setattr(activation, "CGROUP_ROOT", cgroups)
    monkeypatch.setattr(activation, "DB", tmp_path / "db.sqlite3")
    monkeypatch.setattr(activation.subprocess, "check_output", lambda *a, **k: "")
    return proc, cgroups


def test_provider_only_requires_independent_cgroup_evidence(fence):
    _, cgroups = fence
    group = cgroups / "system.slice/arthexis-drive@fixture.service"
    group.mkdir(parents=True)
    events = group / "cgroup.events"
    events.write_text("populated 1\nfrozen 0\n")
    with pytest.raises(activation.CutoverBlocked, match="writer_cgroup_populated"):
        activation.require_stopped_writers(providers_only=True)
    events.write_text("populated 0\nfrozen 0\n")
    activation.require_stopped_writers(providers_only=True)


def test_vanishing_cgroup_requires_fresh_observation(fence, monkeypatch):
    _, cgroups = fence
    group = cgroups / "system.slice/arthexis-publications@fixture.service"
    group.mkdir(parents=True)
    with pytest.raises(activation.CutoverBlocked, match="writer_observation_changed"):
        activation.require_stopped_writers(providers_only=True)
    slept = []
    def finish_teardown(seconds):
        slept.append(seconds)
        group.rmdir()
    monkeypatch.setattr(activation.time, "sleep", finish_teardown)
    activation.wait_stopped_writers(providers_only=True)
    assert len(slept) == 1


def test_service_account_process_never_ignored(fence, monkeypatch):
    import pwd
    proc, _ = fence
    (proc / "123").mkdir()
    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    with pytest.raises(activation.CutoverBlocked, match="service_account_process_present"):
        activation.wait_stopped_writers(timeout=0)
    (proc / "123").rmdir()
    activation.require_stopped_writers()


def test_unsupported_cgroup_is_not_retried(fence, monkeypatch):
    _, cgroups = fence
    (cgroups / "cgroup.controllers").unlink()
    monkeypatch.setattr(activation.time, "sleep", lambda _: pytest.fail("unexpected retry"))
    with pytest.raises(activation.CutoverBlocked, match="cgroup_v2_unavailable"):
        activation.wait_stopped_writers(providers_only=True)


def test_sidecar_preserved_on_refusal(fence):
    sidecar = Path(str(activation.DB) + "-journal")
    sidecar.write_bytes(b"synthetic evidence")
    with pytest.raises(activation.CutoverBlocked, match="store_sidecar_present"):
        activation.wait_stopped_writers(providers_only=True, timeout=0)
    assert sidecar.read_bytes() == b"synthetic evidence"


def test_diagnostic_is_private_and_contains_only_fixed_reason(tmp_path, monkeypatch):
    revision = "a" * 40
    monkeypatch.setattr(activation, "ROOT", tmp_path)
    monkeypatch.setattr(activation.sys, "argv", ["activate.py", revision, "fixture"])
    monkeypatch.setattr(activation.socket, "gethostname", lambda: "fixture")
    monkeypatch.setattr(activation.os, "geteuid", lambda: 0)

    def refuse(_revision):
        raise activation.CutoverBlocked("store_owner_or_mode")

    # The production main changes its process umask. Preserve the test caller's.
    original = os.umask(0o077)
    try:
        monkeypatch.setattr(activation, "handoff", refuse)
        with pytest.raises(activation.CutoverBlocked):
            activation.main()
        path = tmp_path / ".activation-diagnostic.json"
        assert path.stat().st_mode & 0o777 == 0o600
        assert json.loads(path.read_text()) == {
            "schema": 1, "revision": revision, "reason": "store_owner_or_mode"
        }
        monkeypatch.setattr(activation, "handoff", lambda _: None)
        activation.main()
        assert not path.exists()
    finally:
        os.umask(original)


@pytest.mark.parametrize("persistent", [False, True])
def test_preparation_exit_does_not_prove_service_account_drained(fence, tmp_path, monkeypatch, persistent):
    """A completed preparation may be observed before its final process disappears."""
    from contextlib import closing
    import shutil
    import sqlite3
    import pwd

    proc, _ = fence
    snapshot = tmp_path / "snapshot.sqlite"
    backups = tmp_path / "backups"
    backups.mkdir()
    monkeypatch.setattr(activation, "BACKUPS", backups)
    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    monkeypatch.setattr(shutil, "chown", lambda *args, **kwargs: None)
    with closing(sqlite3.connect(snapshot)) as db:
        db.execute("CREATE TABLE base_schemageneration(generation INTEGER)")
        db.execute("INSERT INTO base_schemageneration VALUES(2)")
        db.commit()
    original = snapshot.read_bytes()

    def finish_preparation(target, image, custody, digest):
        work = custody / "pre-4.0"
        verified = work / "verified"
        verified.mkdir(parents=True)
        candidate = verified / "candidate.sqlite"
        with closing(sqlite3.connect(candidate)) as db:
            db.execute("CREATE TABLE base_schemageneration(generation INTEGER)")
            db.execute("INSERT INTO base_schemageneration VALUES(4)")
            db.commit()
        shutil.copyfile(image, verified / "archive.sqlite")
        (verified / "manifest.json").write_text(json.dumps({
            "snapshot_sha256": activation.fingerprint(verified / "archive.sqlite"),
            "integrity": "ok", "foreign_key_errors": 0,
        }))
        (verified / "private-report.json").write_text("{}")
        (work / "prepared.json").write_text(json.dumps({
            "before": digest,
            "verified": {p.name: activation.fingerprint(p) for p in verified.iterdir()},
        }))
        # The manager returned success, but the service-account process still exists.
        (proc / "123").mkdir()

    elapsed = [0.0]

    def sleep(seconds):
        elapsed[0] += seconds
        if not persistent:
            (proc / "123").rmdir()

    monkeypatch.setattr(activation, "run_preparation", finish_preparation)
    monkeypatch.setattr(activation.time, "monotonic", lambda: elapsed[0])
    monkeypatch.setattr(activation.time, "sleep", sleep)
    if persistent:
        with pytest.raises(activation.CutoverBlocked, match="service_account_process_present"):
            activation.prepare_presentation(tmp_path, snapshot)
        assert elapsed[0] == 30
        assert (proc / "123").exists()
    else:
        candidate = activation.prepare_presentation(tmp_path, snapshot)
        assert activation.generation(candidate) == 4
        assert elapsed[0] == 1
        assert not (proc / "123").exists()
    assert snapshot.read_bytes() == original


@pytest.mark.parametrize("unit", ["arthexis-store-preparation.service", "arthexis-schema-maintenance.service"])
def test_maintenance_cgroups_are_part_of_full_writer_fence(fence, monkeypatch, unit):
    import pwd
    _, cgroups = fence
    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    calls = []
    monkeypatch.setattr(activation.subprocess, "check_output", lambda cmd, **kwargs: calls.append(cmd) or "")
    group = cgroups / "arthexis.slice" / unit
    group.mkdir(parents=True)
    events = group / "cgroup.events"
    events.write_text("populated 1\nfrozen 0\n")
    with pytest.raises(activation.CutoverBlocked, match="writer_cgroup_populated"):
        activation.require_stopped_writers()
    assert unit in calls[0]
    events.write_text("populated 0\nfrozen 0\n")
    activation.require_stopped_writers()
