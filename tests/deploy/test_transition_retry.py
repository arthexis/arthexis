"""A corrected cutover may use fresh custody after a verified rollback only."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "retry_activation", Path(__file__).parents[2] / "deployment/production/activate.py"
)
activation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(activation)


@pytest.fixture
def failed(tmp_path, monkeypatch):
    import pwd

    root, backups = tmp_path / "root", tmp_path / "backups"
    root.mkdir(mode=0o700)
    backups.mkdir(mode=0o700)
    old = root / "releases" / ("a" * 40) / "source"
    target = root / "releases" / ("c" * 40) / "source"
    prior = root / "releases" / ("b" * 40) / "source"
    old.mkdir(parents=True)
    target.mkdir(parents=True)
    (target / "transition/v4").mkdir(parents=True)
    (target / "transition/v4/contract.json").write_text(json.dumps({"revision": old.parent.name}))
    (root / "current").symlink_to(old)
    attempt = backups / "transition-v4"
    attempt.mkdir(mode=0o700)
    record = backups / (prior.parent.name + "-fixture")
    record.mkdir(mode=0o700)
    snapshot = record / "before.sqlite3"
    with sqlite3.connect(snapshot) as db:
        db.execute("CREATE TABLE base_schemageneration(generation INTEGER)")
        db.execute("INSERT INTO base_schemageneration VALUES(2)")
    snapshot.chmod(0o600)
    image = attempt / "before.sqlite"
    shutil.copyfile(snapshot, image)
    image.chmod(0o400)
    diagnostic = root / ".activation-diagnostic.json"
    diagnostic.write_text(json.dumps({"schema": 1, "revision": prior.parent.name,
                                      "reason": "activation_failed"}))
    diagnostic.chmod(0o600)
    receipt = record / "rolled-back.json"
    receipt.write_text(json.dumps({"previous": str(old), "target": str(prior)}) + "\n" +
                       json.dumps({"backup": str(snapshot), "evidence": str(record)}))
    receipt.chmod(0o600)
    monkeypatch.setattr(activation, "ROOT", root)
    monkeypatch.setattr(activation, "BACKUPS", backups)
    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    return SimpleNamespace(root=root, backups=backups, old=old, target=target, prior=prior,
                           diagnostic=diagnostic, receipt=receipt, image=image, snapshot=snapshot)


def test_distinct_revision_preserves_before_image(failed):
    before = failed.image.read_bytes()
    path = activation.transition_attempt(failed.target, failed.old)
    assert path == failed.backups / ("transition-v4-retry-" + failed.target.parent.name)
    assert not path.exists()
    assert failed.image.read_bytes() == before
    path.mkdir()
    with pytest.raises(RuntimeError):
        activation.transition_attempt(failed.target, failed.old)
    assert failed.image.read_bytes() == before


@pytest.mark.parametrize("reason", ["before_image_drift", "service_account_process_present"])
def test_multiple_verified_rollbacks_allow_only_new_revision(failed, reason):
    # Fold in a second verified attempt with distinct durable custody.
    retry = activation.transition_attempt(failed.target, failed.old)
    retry.mkdir(mode=0o700)
    second_revision = failed.target.parent.name
    second_record = failed.backups / (second_revision + "-fixture")
    second_record.mkdir(mode=0o700)
    second_snapshot = second_record / "before.sqlite3"
    shutil.copyfile(failed.snapshot, second_snapshot)
    second_snapshot.chmod(0o600)
    second_image = retry / "before.sqlite"
    shutil.copyfile(second_snapshot, second_image)
    second_image.chmod(0o400)
    second_receipt = second_record / "rolled-back.json"
    second_receipt.write_text(json.dumps({
        "previous": str(failed.old), "target": str(failed.target),
    }) + "\n" + json.dumps({
        "backup": str(second_snapshot), "evidence": str(second_record),
    }))
    second_receipt.chmod(0o600)
    failed.diagnostic.write_text(json.dumps({"schema": 1, "revision": second_revision,
                                             "reason": reason}))
    third = failed.target.parent.with_name("d" * 40) / "source"
    third.mkdir(parents=True)
    (third / "transition/v4").mkdir(parents=True)
    shutil.copyfile(failed.target / "transition/v4/contract.json",
                    third / "transition/v4/contract.json")
    assert activation.transition_attempt(third, failed.old) == failed.backups / (
        "transition-v4-retry-" + "d" * 40
    )
    assert failed.image.read_bytes() == second_image.read_bytes()
    assert second_receipt.exists()
    with pytest.raises(RuntimeError):
        activation.transition_attempt(failed.target, failed.old)
    # A stale diagnostic cannot authorize another new reservation.
    failed.diagnostic.write_text(json.dumps({"schema": 1, "revision": failed.prior.parent.name,
                                             "reason": "activation_failed"}))
    with pytest.raises(RuntimeError):
        activation.transition_attempt(third, failed.old)


def test_integrity_and_backup_close_all_sqlite_handles(tmp_path):
    from contextlib import closing

    store = tmp_path / "store.sqlite"
    with closing(sqlite3.connect(store)) as db:
        db.execute("CREATE TABLE fixture(id INTEGER)")
        db.commit()
    def handles(path):
        identity = path.stat()
        count = 0
        for fd in Path("/proc/self/fd").iterdir():
            try:
                count += os.path.samestat(fd.stat(), identity)
            except FileNotFoundError:
                continue
        return count
    assert handles(store) == 0
    activation.checked_db(store)
    assert handles(store) == 0
    backup = tmp_path / "snapshot.sqlite"
    activation.backup(store, backup)
    assert handles(store) == handles(backup) == 0


def test_writer_gate_preserves_exact_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(activation, "ROOT", tmp_path)
    revision = "a" * 40
    activation.seal_writer_gate(revision)
    path = tmp_path / ".writer-fence"
    assert path.read_text() == revision + "\n"
    with pytest.raises(FileExistsError):
        activation.seal_writer_gate(revision)
    with pytest.raises(RuntimeError):
        activation.release_writer_gate("b" * 40)
    assert path.exists()
    activation.release_writer_gate(revision)
    assert not path.exists()


@pytest.mark.parametrize("damage", ["pending", "activated", "missing_receipt", "same_revision",
                                    "before_changed", "bad_receipt", "redirect", "ambiguous"])
def test_unverified_rollback_refused(failed, damage):
    target = failed.target
    if damage == "pending":
        (failed.root / ".activation-pending").touch()
    elif damage == "activated":
        (failed.receipt.parent / "activated.json").touch()
    elif damage == "missing_receipt":
        failed.receipt.unlink()
    elif damage == "same_revision":
        target = failed.prior
    elif damage == "before_changed":
        failed.snapshot.write_bytes(b"mismatched")
    elif damage == "bad_receipt":
        failed.receipt.write_text("{}\n{}")
    elif damage == "redirect":
        failed.image.unlink()
        failed.image.symlink_to(failed.snapshot)
    elif damage == "ambiguous":
        (failed.backups / (failed.prior.parent.name + "-other")).mkdir()
    with pytest.raises((RuntimeError, OSError)):
        activation.transition_attempt(target, failed.old)
    assert not list(failed.backups.glob("transition-v4-retry-*"))


def test_preparation_uses_exit_status_and_durable_evidence_not_pipe(tmp_path, monkeypatch):
    captured = []

    def complete(args, **kwargs):
        captured.append((args, kwargs))
        # The service's output is not an activation proof.
        return SimpleNamespace(returncode=0, stdout=b"manager output")

    monkeypatch.setattr(activation.subprocess, "run", complete)
    activation.run_preparation(tmp_path, tmp_path / "before", tmp_path / "custody", "a" * 64)
    args, options = captured[0]
    assert "--wait" in args and "--service-type=exec" in args
    assert "--pipe" not in args and "--collect" not in args
    assert "StandardOutput=null" in args and "StandardError=null" in args
    assert options["stdout"] == options["stderr"] == activation.subprocess.DEVNULL

    monkeypatch.setattr(activation.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=7))
    with pytest.raises(activation.CutoverBlocked, match="preparation_process_failed"):
        activation.run_preparation(tmp_path, tmp_path / "before", tmp_path / "custody", "a" * 64)

    def unavailable(*a, **k):
        raise activation.subprocess.TimeoutExpired("fixture", 1)

    monkeypatch.setattr(activation.subprocess, "run", unavailable)
    with pytest.raises(activation.CutoverBlocked, match="preparation_process_unavailable"):
        activation.run_preparation(tmp_path, tmp_path / "before", tmp_path / "custody", "a" * 64)


def test_original_and_two_distinct_retries_require_complete_chain(failed):
    """Model the actual ABB history shape, not merely one prior retry."""
    from contextlib import closing

    def revision(letter):
        target = failed.root / "releases" / (letter * 40) / "source"
        (target / "transition/v4").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(failed.target / "transition/v4/contract.json",
                        target / "transition/v4/contract.json")
        return target

    def retain(prior, reason, sequence):
        attempt = activation.transition_attempt(prior, failed.old)
        attempt.mkdir(mode=0o700)
        record = failed.backups / (prior.parent.name + "-fixture")
        record.mkdir(mode=0o700)
        snapshot = record / "before.sqlite3"
        shutil.copyfile(failed.snapshot, snapshot)
        # Production can acquire new legitimate writes between attempts.
        with closing(sqlite3.connect(snapshot)) as db:
            db.execute("CREATE TABLE attempt_fixture(sequence INTEGER)")
            db.execute("INSERT INTO attempt_fixture VALUES(?)", (sequence,))
            db.commit()
        snapshot.chmod(0o600)
        image = attempt / "before.sqlite"
        shutil.copyfile(snapshot, image)
        image.chmod(0o400)
        receipt = record / "rolled-back.json"
        receipt.write_text(json.dumps({"previous": str(failed.old), "target": str(prior)}) + "\n" +
                           json.dumps({"backup": str(snapshot), "evidence": str(record)}))
        receipt.chmod(0o600)
        os.utime(receipt, ns=(sequence * 10**9, sequence * 10**9))
        failed.diagnostic.write_text(json.dumps({"schema": 1, "revision": prior.parent.name,
                                                 "reason": reason}))
        return image, snapshot, receipt

    os.utime(failed.receipt, ns=(10**9, 10**9))
    first_retry = retain(failed.target, "before_image_drift", 2)
    second_retry = retain(revision("d"), "service_account_process_present", 3)
    fresh = revision("e")
    evidence = [failed.image, failed.snapshot, failed.receipt, *first_retry, *second_retry]
    original = {path: path.read_bytes() for path in evidence}
    assert len({activation.fingerprint(path) for path in (failed.image, first_retry[0], second_retry[0])}) == 3
    assert activation.transition_attempt(fresh, failed.old) == failed.backups / (
        "transition-v4-retry-" + fresh.parent.name
    )
    assert {path: path.read_bytes() for path in evidence} == original
    # A newest diagnostic cannot conceal damage in an older retained attempt.
    middle = first_retry[1]
    middle.write_bytes(b"changed middle custody")
    with pytest.raises(RuntimeError, match="prior before-image mismatch"):
        activation.transition_attempt(fresh, failed.old)
