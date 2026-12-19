"""Offline shell fixture: no GitHub credentials, network or real dispatch."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.workflow
WORKFLOWS = Path(".github/workflows")
HEAD = "a" * 40
BASE = "b" * 40


def _run(tmp_path, scenario):
    document = yaml.safe_load((WORKFLOWS / "ci-label-dispatch.yml").read_text())
    script = document["jobs"]["dispatch"]["steps"][0]["run"]
    stub = tmp_path / "gh"
    stub.write_text(
        "#!" + sys.executable + "\n" + '''
import json, os, sys
from pathlib import Path

scenario = os.environ["SCENARIO"]
args = sys.argv[1:]
trace = Path(os.environ["TRACE"])
with trace.open("a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["workflow", "run"]:
    sys.exit(0)
endpoint = args[1]
if "/collaborators/" in endpoint:
    print("read" if scenario == "actor" else "write")
elif "/git/ref/" in endpoint:
    print("d" * 40 if scenario == "base" else "b" * 40)
elif "/contents/" in endpoint:
    print("d" * 40 if scenario == "changed" and endpoint.endswith("a" * 40) else "c" * 40)
elif "/pulls/" in endpoint:
    previous = sum(1 for line in trace.read_text().splitlines() if "/pulls/" in line)
    repo = "fork/project" if scenario == "fork" else "arthexis/arthexis"
    print(json.dumps({
        "state": "closed" if scenario == "closed" else "open",
        "head": {"repo": {"full_name": repo}, "ref": "feature/test",
                 "sha": ("e" if scenario == "stale" and previous > 1 else "a") * 40},
        "base": {"repo": {"full_name": "arthexis/arthexis"}, "ref": "main", "sha": "b" * 40},
        "labels": [{"name": "on-hold"}] if scenario == "hold" else [{"name": "workflow"}],
    }))
else:
    sys.exit(9)
'''
    )
    stub.chmod(0o700)
    trace = tmp_path / "trace"
    env = {
        **os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "TRACE": str(trace), "SCENARIO": scenario, "REPOSITORY": "arthexis/arthexis",
        "PR_NUMBER": "42", "ACTION": "labeled", "DEFAULT_BRANCH": "main",
        "LABEL_ACTOR": "maintainer", "CHANGED_LABEL": "unrelated" if scenario == "irrelevant" else "workflow",
    }
    result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=10)
    calls = [json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
    return result, [call for call in calls if call[:2] == ["workflow", "run"]]


@pytest.mark.parametrize("scenario", ["actor", "fork", "closed", "changed", "stale", "base", "hold", "irrelevant"])
def test_refuses_untrusted_or_stale_dispatch(tmp_path, scenario):
    result, dispatches = _run(tmp_path, scenario)
    assert dispatches == []
    if scenario in {"changed", "stale", "base", "hold"}:
        assert result.returncode != 0


def test_exact_reviewed_workflow_dispatch(tmp_path):
    result, dispatches = _run(tmp_path, "valid")
    assert result.returncode == 0, result.stderr
    assert len(dispatches) == 1
    command = dispatches[0]
    assert command[2] == "python-compatibility.yml"
    assert command[command.index("--ref") + 1] == "feature/test"
    assert "head_sha=" + HEAD in command
    assert "base_sha=" + BASE in command


@pytest.mark.parametrize("name", ["python-compatibility.yml", "python-package.yml",
                                 "python-quality.yml", "secret-scan.yml"])
def test_checkout_jobs_fence_dispatched_head(name):
    document = yaml.safe_load((WORKFLOWS / name).read_text())
    for job in document["jobs"].values():
        steps = job["steps"]
        for index, step in enumerate(steps):
            if step.get("uses", "").startswith("actions/checkout@"):
                gate = steps[index - 1]
                assert gate["name"] == "Fence label-driven CI to its requested commit"
                assert '[[ "$GITHUB_SHA" == "$EXPECTED_HEAD" ]]' in gate["run"]
                assert step["with"]["persist-credentials"] is False


@pytest.mark.parametrize(("version", "integration", "workflow", "expected"), [
    ("3.12", "false", "false", ["default", "migration", "reconciliation_e2e"]),
    ("3.12", "true", "false", ["integration", "migration", "reconciliation_e2e"]),
    ("3.12", "false", "true", ["workflow"]),
    ("3.13", "false", "false", ["default"]),
    ("3.13", "true", "false", ["integration"]),
    ("3.13", "false", "true", ["workflow"]),
])
def test_compatibility_workflow_preserves_test_coverage(tmp_path, version, integration, workflow, expected):
    doc = yaml.safe_load((WORKFLOWS / "python-compatibility.yml").read_text())
    job = doc["jobs"]["tests"]
    script = next(step["run"] for step in job["steps"] if step.get("id") == "tests")
    classify = doc["jobs"]["classify"]["steps"][-1]["run"]
    assert """matrix='["3.12"]'""" in classify
    assert """matrix='["3.12","3.13"]'""" in classify
    assert doc[True]["workflow_dispatch"]["inputs"]["include_python_313"]["default"] is False
    assert "github.event_name == 'workflow_dispatch' && !inputs.pr_number" in doc["jobs"]["classify"]["steps"][-1]["env"]["EXPLORE_PYTHON_313"]
    assert doc["jobs"]["compatibility"]["name"] == "python / Python compatibility"

    stub = tmp_path / "python"
    stub.write_text('#!/bin/sh\nfor arg; do last="$arg"; done\nprintf "%s\\n" "$last"\n')
    stub.chmod(0o700)
    env = {**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
           "PYTHON_VERSION": version, "INTEGRATION_PR": integration, "WORKFLOW_PR": workflow}
    result = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    suites = {"not workflow and not reconciliation_e2e and not migration": "default",
              "not reconciliation_e2e and not migration": "integration"}
    assert [suites.get(marker, marker) for marker in result.stdout.splitlines()] == expected


@pytest.mark.parametrize(("changed", "version_pr", "integration_pr", "explore", "matrix", "workflow_only", "mixed"), [
    (".github/workflows/python-compatibility.yml", "false", "false", "false", ["3.12"], "false", "true"),
    (".github/workflows/python-compatibility.yml", "false", "false", "true", ["3.12", "3.13"], "false", "true"),
    (".github/workflows/python-package.yml", "false", "false", "false", ["3.12"], "true", "false"),
    (".github/workflows/python-package.yml", "false", "false", "true", ["3.12"], "true", "false"),
    (".github/workflows/python-compatibility.yml", "true", "false", "false", ["3.12"], "false", "false"),
    (".github/workflows/python-compatibility.yml", "true", "false", "true", ["3.12"], "false", "false"),
    (".github/workflows/python-package.yml", "false", "true", "false", ["3.12"], "false", "false"),
])
def test_compatibility_definition_exercises_its_own_matrix(
    tmp_path, changed, version_pr, integration_pr, explore, matrix, workflow_only, mixed
):
    doc = yaml.safe_load((WORKFLOWS / "python-compatibility.yml").read_text())
    step = doc["jobs"]["classify"]["steps"][-1]
    stub = tmp_path / "git"
    stub.write_text('#!/bin/sh\nprintf "%s\\n" "$CHANGED_PATH"\n')
    stub.chmod(0o700)
    output = tmp_path / "scope"
    env = {**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
           "CHANGED_PATH": changed, "VERSION_PR": version_pr, "INTEGRATION_PR": integration_pr,
           "EXPLORE_PYTHON_313": explore,
           "BASE_SHA": BASE, "HEAD_SHA": HEAD, "GITHUB_OUTPUT": str(output)}
    result = subprocess.run(["bash", "-c", step["run"]], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    scope = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert json.loads(scope["matrix"]) == matrix
    assert (scope["workflow_only"], scope["mixed_scope"]) == (workflow_only, mixed)
