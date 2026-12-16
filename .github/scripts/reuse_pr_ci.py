"""Reconcile native pre-merge workflow evidence; uncertainty runs native CI."""
from datetime import datetime, timedelta
import json
import os
import re
import sys
import urllib.parse
import urllib.request

SHA = re.compile(r"[a-f0-9]{40}")
JOBS = {
    "python-quality.yml": ("python / Quality",),
    "python-package.yml": ("python / Package", "python / Clean install"),
    "python-compatibility.yml": ("Tests (Python 3.12)", "Tests (Python 3.13)"),
}
MARKER = "Reusable full CI v1"


def api(path, query=None):
    url = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + "/" + path
    if query:
        url += "?" + urllib.parse.urlencode(query)
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as response:
        return json.load(response)


def unavailable(reason):
    print("CI evidence unavailable: " + reason)
    return None


def reconcile(get, workflow, target, before, repo):
    if workflow not in JOBS or not all(SHA.fullmatch(x) for x in (target, before)):
        return unavailable("unsupported workflow or invalid revision")
    if target == before or before == "0" * 40:
        return unavailable("nonstandard push baseline")
    pulls = get(f"commits/{target}/pulls", {"per_page": 100})
    matches = [p for p in pulls if p.get("merge_commit_sha") == target and p.get("merged_at")]
    if len(pulls) >= 100 or len(matches) != 1:
        return unavailable("missing or ambiguous merged PR")
    pr = matches[0]
    head, base = pr["head"], pr["base"]
    sha = head["sha"]
    if (not SHA.fullmatch(sha) or base["sha"] != before or base["ref"] != "main"
            or head["repo"]["id"] != repo or base["repo"]["id"] != repo):
        return unavailable("PR repository or base mismatch")
    merged = get(f"git/commits/{target}")
    tested = get(f"git/commits/{sha}")
    tree = merged["tree"]["sha"]
    if (merged["sha"] != target or tested["sha"] != sha or not SHA.fullmatch(tree)
            or tested["tree"]["sha"] != tree):
        return unavailable("tested and merged trees differ")
    comparison = get(f"compare/{before}...{sha}", {"per_page": 1})
    if comparison["merge_base_commit"]["sha"] != before:
        return unavailable("tested head does not include push base")
    rows = get(f"actions/workflows/{workflow}/runs",
               {"head_sha": sha, "event": "pull_request", "per_page": 100})
    runs = rows["workflow_runs"]
    if not runs or rows["total_count"] != len(runs) or len(runs) >= 100:
        return unavailable("missing or incomplete native run listing")
    run = max(runs, key=lambda r: r["id"])
    if (run["head_sha"] != sha or run["event"] != "pull_request"
            or run["head_branch"] != head["ref"] or run["path"] != ".github/workflows/" + workflow
            or run["repository"]["id"] != repo or run["head_repository"]["id"] != repo
            or run["status"] != "completed" or run["conclusion"] != "success"
            or run["updated_at"] > pr["merged_at"]):
        return unavailable("latest native run not successful before merge")
    if datetime.fromisoformat(pr["merged_at"]) - datetime.fromisoformat(run["updated_at"]) > timedelta(days=7):
        return unavailable("pre-merge CI evidence expired")
    attempt = run["run_attempt"]
    jobs = get(f"actions/runs/{run['id']}/attempts/{attempt}/jobs", {"per_page": 100})
    rows = jobs["jobs"]
    if jobs["total_count"] != len(rows) or len(rows) >= 100:
        return unavailable("incomplete native job listing")
    evidence = []
    marker = f"{MARKER} PR {pr['number']} {before} {sha}"
    for name in JOBS[workflow]:
        found = [j for j in rows if j["name"] == name]
        if len(found) != 1:
            return unavailable("required job missing or ambiguous")
        j = found[0]
        if (j["head_sha"] != sha or j["run_id"] != run["id"] or j["run_attempt"] != attempt
                or j["status"] != "completed" or j["conclusion"] != "success" or j["completed_at"] > pr["merged_at"]
                or sum(s["name"] == marker and s["conclusion"] == "success" for s in j["steps"]) != 1):
            return unavailable("full pre-merge marker or exact job provenance missing")
        evidence.append(j["id"])
    return dict(workflow=workflow, repository=repo, pr=pr["number"], base=before,
                tested_sha=sha, merge_sha=target, tree=tree, run_id=run["id"],
                attempt=attempt, jobs=evidence)


def main():
    try:
        receipt = reconcile(api, sys.argv[1], os.environ["GITHUB_SHA"],
                            os.environ["BEFORE_SHA"], int(os.environ["GITHUB_REPOSITORY_ID"]))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        receipt = None
    print(json.dumps(receipt) if receipt else "No reusable complete evidence; run native CI.")
    if receipt and os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            print("Verified native pre-merge evidence:\n\n```json", json.dumps(receipt, indent=2), "```", sep="\n", file=summary)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("reuse=" + ("true" if receipt else "false"), file=out)


if __name__ == "__main__":
    main()
