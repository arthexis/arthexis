"""Protect the CI Base invocation and exact PR release evidence."""

from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.workflow
WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def test_central_trigger_guard_runs_before_evidence():
    doc = yaml.load((WORKFLOWS / "python-quality.yml").read_text(), Loader=yaml.BaseLoader)
    steps = doc["jobs"]["quality"]["steps"]
    guard, = (s for s in steps if s.get("name") == "Check workflow triggers with CI Base")
    assert "if" not in guard and "continue-on-error" not in guard
    assert steps.index(guard) < next(i for i, s in enumerate(steps) if s.get("id") == "tree_evidence")
    script = guard["run"]
    pin = "883d51552a22ac404782893d3968f143baaedf36"
    digest = "288398a5bedf53d6978c3c6b19a14a8bd103a7a377a7776c295443686f3e41f5"
    download = f"https://raw.githubusercontent.com/arthexis/ci-base/{pin}/check_triggers.py"
    verify = f'echo "{digest}  check_triggers.py" | sha256sum --check -'
    check = 'python -I check_triggers.py "$GITHUB_WORKSPACE" --repo arthexis/arthexis --default-branch main'
    assert script.index(download) < script.index(verify) < script.index(check)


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
