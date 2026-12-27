from __future__ import annotations

import json
from pathlib import Path

import pytest

from .rehearsal import legacy_installation, run_rehearsal, sha256


@pytest.fixture(scope="session")
def reconciled_e2e_baseline(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    root = tmp_path_factory.mktemp("rehearsal-e2e-baseline")
    legacy = root / "legacy"
    source_database = legacy_installation(legacy)
    source_sha = sha256(source_database)
    output = root / "rehearsal"

    completed = run_rehearsal(
        legacy, output, "--batch-size", "1", "--cutover", data_dir=root / "current-data"
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)

    return {
        "root": root,
        "legacy_path": legacy,
        "source_database": source_database,
        "source_sha256": source_sha,
        "rehearsal_root": output,
        "capture_path": Path(str(result["capture"]["path"])),
        "fixture_path": Path(str(result["fixture"]["path"])),
        "destination_database": Path(str(result["destination_database"])),
        "resource_report": Path(str(result["resource_report"])),
        "json_report": Path(str(result["json_report"])),
        "text_report": Path(str(result["text_report"])),
        "go_bundle": Path(str(result["go_bundle"])),
        "result": result,
    }
