"""Tests for cross-major reconciliation from disposable fixtures."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from arthexis.reconciliation.capture import capture_legacy_installation
from arthexis.reconciliation.fixture import restore_fixture
from arthexis.reconciliation.source import classify_database
from arthexis.reconciliation.workspace import verify_fixture_source, write_failure_receipt

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fixture(tmp_path: Path):
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    database = legacy / "db.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE django_migrations "
            "(id INTEGER PRIMARY KEY, app TEXT, name TEXT, applied TEXT)"
        )
        connection.execute(
            "INSERT INTO django_migrations(app, name, applied) "
            "VALUES ('core', '0001_initial', '2024-01-01')"
        )
        connection.execute(
            "CREATE TABLE core_rfid "
            "(id INTEGER PRIMARY KEY, rfid TEXT, active INTEGER)"
        )
        connection.execute(
            "INSERT INTO core_rfid(rfid, active) VALUES ('legacy-card', 1)"
        )

    capture = capture_legacy_installation(
        legacy,
        tmp_path / "captures",
        now=datetime(2026, 9, 25, 14, 0, tzinfo=timezone.utc),
    )
    return restore_fixture(
        capture.path,
        tmp_path / "fixtures",
        now=datetime(2026, 9, 25, 14, 5, tzinfo=timezone.utc),
    )


def _run_reconciliation(
    fixture: Path,
    tmp_path: Path,
    *,
    batch_size: int | None = None,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["ARTHEXIS_DATA_DIR"] = str(tmp_path / "current-data")
    environment.pop("ARTHEXIS_DATABASE_PATH", None)
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "reconcile.py"),
        "reconcile-fixture",
        str(fixture),
        "--nice",
        "0",
    ]
    if batch_size is not None:
        command.extend(["--batch-size", str(batch_size)])
    return subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.reconciliation_e2e
def test_reconcile_fixture_creates_fresh_v2_output_without_mutating_source(
    reconciled_e2e_baseline,
):
    fixture = Path(reconciled_e2e_baseline["fixture_path"])
    source_database = Path(reconciled_e2e_baseline["source_database"])
    source_sha = str(reconciled_e2e_baseline["source_sha256"])
    destination_from_fixture = Path(reconciled_e2e_baseline["destination_database"])

    assert _sha256(source_database) == source_sha

    destination = fixture / "reconciled.sqlite3"
    assert classify_database(destination) == "v2"
    with sqlite3.connect(destination) as connection:
        generation = connection.execute(
            "SELECT generation FROM base_schemageneration"
        ).fetchone()[0]
        tariffs = connection.execute(
            "SELECT COUNT(*) FROM energy_energytariff"
        ).fetchone()[0]
    assert generation == 2
    assert tariffs == 1

    receipt = json.loads(
        (fixture / "reconciliation.json").read_text(encoding="utf-8")
    )
    assert receipt["status"] == "success"
    assert receipt["destination_database"]["classification"] == "v2"
    assert receipt["reconciliation"]["imported"]["energy_tariffs"] == 1
    assert receipt["resource_policy"]["batch_size"] == 1
    assert receipt["resource_usage"]["elapsed_seconds"] >= 0
    assert destination_from_fixture == destination

def test_reconcile_fixture_refuses_to_overwrite_output(tmp_path):
    fixture = _fixture(tmp_path)
    destination = fixture.path / "reconciled.sqlite3"
    destination.touch()

    completed = _run_reconciliation(fixture.path, tmp_path)

    assert completed.returncode != 0
    assert "already exists" in completed.stderr


def test_fixture_verification_rejects_modified_source(tmp_path):
    fixture = _fixture(tmp_path)
    with sqlite3.connect(fixture.database_path) as connection:
        connection.execute(
            "INSERT INTO core_rfid(rfid, active) VALUES ('unexpected', 1)"
        )

    with pytest.raises(ValueError, match="changed after restore"):
        verify_fixture_source(fixture.path)


def test_reconciliation_failure_receipt_preserves_diagnostics_without_source_mutation(tmp_path):
    fixture = _fixture(tmp_path)
    source_sha = _sha256(fixture.database_path)

    receipt = write_failure_receipt(
        fixture.path,
        RuntimeError("synthetic reconciliation failure"),
    )

    assert receipt is not None
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    assert payload["status"] == "failed"
    assert payload["error"]["type"] == "RuntimeError"
    assert "synthetic reconciliation failure" in payload["error"]["message"]
    assert _sha256(fixture.database_path) == source_sha


@pytest.mark.reconciliation_e2e
def test_technical_history_remains_in_source_and_blocks_cutover(tmp_path):
    from arthexis.reconciliation.verification import verify_reconciliation

    fixture = _fixture(tmp_path)
    before = _sha256(fixture.database_path)
    result = _run_reconciliation(fixture.path, tmp_path)
    assert result.returncode == 0, result.stderr
    assert _sha256(fixture.database_path) == before
    receipt = json.loads((fixture.path / "reconciliation.json").read_text())
    assert receipt["reconciliation"]["deferred_technical"] == {"core_rfid": 1}
    with sqlite3.connect(fixture.path / "reconciled.sqlite3") as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'cards_%' AND type='table'").fetchall() == []
    verification = verify_reconciliation(fixture.path)
    assert verification.decision == "NO-GO"
    assert any("external technical custody" in failure for failure in verification.report["failures"])
    # Removing the deferred count from a receipt cannot authorize cutover.
    receipt["reconciliation"].pop("deferred_technical")
    (fixture.path / "reconciliation.json").write_text(json.dumps(receipt))
    assert verify_reconciliation(fixture.path).decision == "NO-GO"
