"""Keep the release evidence contract until the central guard is pinned."""

from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.workflow
WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def test_only_pr_and_explicit_entry_points():
    for file in sorted(WORKFLOWS.glob("*.y*ml")):
        events = yaml.load(file.read_text(), Loader=yaml.BaseLoader)["on"]
        assert isinstance(events, dict) and events, file
        assert set(events) <= {
            "pull_request", "pull_request_target", "workflow_call", "workflow_dispatch"
        }, file


@pytest.mark.parametrize("file,job", [
    ("python-quality", "quality"),
    ("python-package", "package"),
    ("python-package", "clean-install"),
    ("python-compatibility", "tests"),
    ("secret-scan", "gitleaks"),
])
def test_exact_tree_evidence(file, job):
    doc = yaml.load((WORKFLOWS / f"{file}.yml").read_text(), Loader=yaml.BaseLoader)
    assert "pull_request" in doc["on"]
    steps = doc["jobs"][job]["steps"]
    assert any(s.get("id") == "tree_evidence" for s in steps)
    assert steps[-1]["name"].startswith("Reusable full CI v1 PR ")
    assert steps[-1]["if"] == "steps.tree_evidence.outputs.equivalent == 'true'"
