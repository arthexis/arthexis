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
