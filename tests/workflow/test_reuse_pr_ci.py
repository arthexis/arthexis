"""Native evidence must bind the actual tested tree."""
import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.workflow
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("reuse_pr_ci", ROOT / ".github/scripts/reuse_pr_ci.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
BASE, HEAD, MERGE, TREE = ("a"*40, "b"*40, "c"*40, "d"*40)
WORKFLOW = "python-compatibility.yml"
MERGED = "2026-12-16T02:10:00Z"
COMPLETED = "2026-12-16T02:09:00Z"


@pytest.fixture
def native():
    identity = {"id": 123}
    pr = dict(number=7, merge_commit_sha=MERGE, merged_at=MERGED,
              base=dict(sha=BASE, ref="main", repo=identity),
              head=dict(sha=HEAD, ref="feature", repo=identity))
    run = dict(id=1, run_attempt=1, head_sha=HEAD, head_branch="feature",
               event="pull_request", path=".github/workflows/"+WORKFLOW,
               repository=identity, head_repository=identity,
               status="completed", conclusion="success", updated_at=COMPLETED)
    jobs = [dict(id=i, name=name, head_sha=HEAD, run_id=1, run_attempt=1,
                 status="completed", conclusion="success", completed_at=COMPLETED,
                 steps=[dict(name=f"{ci.MARKER} PR 7 {BASE} {HEAD}", conclusion="success")])
            for i, name in enumerate(ci.JOBS[WORKFLOW], 1)]
    return {
        f"commits/{MERGE}/pulls": [pr],
        f"git/commits/{MERGE}": dict(sha=MERGE, tree={"sha": TREE}),
        f"git/commits/{HEAD}": dict(sha=HEAD, tree={"sha": TREE}),
        f"compare/{BASE}...{HEAD}": dict(merge_base_commit={"sha": BASE}),
        f"actions/workflows/{WORKFLOW}/runs": dict(total_count=1, workflow_runs=[run]),
        "actions/runs/1/attempts/1/jobs": dict(total_count=len(jobs), jobs=jobs),
    }


def resolve(native):
    return ci.reconcile(lambda path, query=None: native[path], WORKFLOW, MERGE, BASE, 123)


def test_native_reuse(native):
    assert resolve(native) == dict(workflow=WORKFLOW, repository=123, pr=7,
                                  base=BASE, tested_sha=HEAD, merge_sha=MERGE,
                                  tree=TREE, run_id=1, attempt=1, jobs=[1])


@pytest.mark.parametrize("case", [
    "direct_push", "ambiguous_pr", "base_moved", "different_tree",
    "base_not_ancestor", "incomplete_runs", "failed_latest", "late_run",
    "partial_matrix", "wrong_runtime", "wrong_attempt", "missing_marker", "skipped_marker",
    "wrong_pr_marker", "duplicate_job", "incomplete_jobs",
])
def test_uncertainty_requires_native_ci(native, case):
    pulls = native[f"commits/{MERGE}/pulls"]
    runs = native[f"actions/workflows/{WORKFLOW}/runs"]
    jobs = native["actions/runs/1/attempts/1/jobs"]
    if case == "direct_push":
        pulls.clear()
    elif case == "ambiguous_pr":
        pulls.append(dict(pulls[0]))
    elif case == "base_moved":
        pulls[0]["base"]["sha"] = "e"*40
    elif case == "different_tree":
        native[f"git/commits/{MERGE}"]["tree"]["sha"] = "e"*40
    elif case == "base_not_ancestor":
        native[f"compare/{BASE}...{HEAD}"]["merge_base_commit"]["sha"] = "e"*40
    elif case == "incomplete_runs":
        runs["total_count"] += 1
    elif case == "failed_latest":
        runs["workflow_runs"].append({**runs["workflow_runs"][0], "id": 2, "conclusion": "failure"})
        runs["total_count"] += 1
    elif case == "late_run":
        runs["workflow_runs"][0]["updated_at"] = "2026-12-16T02:11:00Z"
    elif case == "partial_matrix":
        jobs["jobs"].pop()
        jobs["total_count"] -= 1
    elif case == "wrong_runtime":
        jobs["jobs"][0]["name"] = "Tests (Python 3.13)"
    elif case == "wrong_attempt":
        jobs["jobs"][0]["run_attempt"] = 2
    elif case == "missing_marker":
        jobs["jobs"][0]["steps"].clear()
    elif case == "skipped_marker":
        jobs["jobs"][0]["steps"][0]["conclusion"] = "skipped"
    elif case == "wrong_pr_marker":
        jobs["jobs"][0]["steps"][0]["name"] = "wrong PR"
    elif case == "duplicate_job":
        jobs["jobs"].append(dict(jobs["jobs"][0]))
        jobs["total_count"] += 1
    else:
        jobs["total_count"] += 1
    assert resolve(native) is None


@pytest.mark.parametrize("workflow", list(ci.JOBS))
def test_all_reused_workflows_bind_every_required_job(native, workflow):
    run = native[f"actions/workflows/{WORKFLOW}/runs"]["workflow_runs"][0]
    run["path"] = ".github/workflows/" + workflow
    native[f"actions/workflows/{workflow}/runs"] = dict(total_count=1, workflow_runs=[run])
    j = native["actions/runs/1/attempts/1/jobs"]["jobs"][0]
    rows = [{**j, "name": name, "id": i} for i, name in enumerate(ci.JOBS[workflow], 1)]
    native["actions/runs/1/attempts/1/jobs"] = dict(total_count=len(rows), jobs=rows)
    get = lambda path, query=None: native[path]
    assert ci.reconcile(get, workflow, MERGE, BASE, 123)["jobs"] == list(range(1, len(rows)+1))
    rows[0]["status"] = "in_progress"
    assert ci.reconcile(get, workflow, MERGE, BASE, 123) is None


def test_expired_evidence(native):
    native[f"actions/workflows/{WORKFLOW}/runs"]["workflow_runs"][0]["updated_at"] = "2026-12-01T00:00:00Z"
    assert resolve(native) is None


@pytest.mark.parametrize("equivalent", [True, False])
def test_actual_checked_out_merge_tree(tmp_path, equivalent):
    import os
    import subprocess
    import yaml
    doc = yaml.safe_load((ROOT / ".github/workflows/python-compatibility.yml").read_text())
    probe = next(s["run"] for s in doc["jobs"]["tests"]["steps"] if s.get("id") == "tree_evidence")
    env = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, env=env, text=True).strip()

    git("init", "-q", "-b", "main")
    (tmp_path / "code").write_text("base")
    git("add", "code")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    git("switch", "-qc", "feature")
    (tmp_path / "code").write_text("tested")
    git("commit", "-qam", "feature")
    head = git("rev-parse", "HEAD")
    tree = git("rev-parse", "HEAD^{tree}" if equivalent else base+"^{tree}")
    synthetic = git("commit-tree", tree, "-p", base, "-p", head, "-m", "synthetic")
    git("checkout", "-q", "--detach", synthetic)
    out = tmp_path / "output"
    subprocess.run(["bash", "-c", probe], cwd=tmp_path, check=True,
                   env={**env, "BASE": base, "HEAD": head, "GITHUB_SHA": synthetic,
                        "GITHUB_OUTPUT": str(out)})
    assert out.exists() == equivalent
