"""Shared scoped GitHub work reads; never retain bodies, comments or diffs."""
from datetime import datetime, timezone
import re

MAX_WORK = 200
PAGE = 50


def _get(client, path):
    status, data = client.call("GET", path)
    if status != 200:
        raise ValueError("GitHub work read failed")
    return data


def _identity(client, scope, *, check_count=True):
    if (type(scope["id"]) is not int or not 0 < scope["id"] < 2**53
            or not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", scope["name"])):
        raise ValueError("Invalid repository scope")
    counts = set()
    for path in (f'repositories/{scope["id"]}', f'repos/{scope["name"]}'):
        data = _get(client, path)
        if data.get("id") != scope["id"] or data.get("full_name") != scope["name"]:
            raise ValueError("Repository identity changed")
        if not check_count:
            continue
        count = data.get("open_issues_count")
        if type(count) is not int or not 0 <= count <= MAX_WORK:
            raise ValueError("Open work count unavailable or exceeds budget")
        counts.add(count)
    if not check_count:
        return None
    if len(counts) != 1:
        raise ValueError("Open work count changed")
    return counts.pop()


def _pages(client, path):
    seen = set()
    for page in range(1, MAX_WORK // PAGE + 2):
        rows = _get(client, f"{path}&per_page={PAGE}&page={page}")
        if type(rows) is not list or len(rows) > PAGE:
            raise ValueError("Invalid work page")
        for row in rows:
            ident = row["id"]
            if type(ident) is not int or ident <= 0 or ident in seen or len(seen) >= MAX_WORK:
                raise ValueError("Work pagination changed or exceeded budget")
            seen.add(ident)
            yield row
        if len(rows) < PAGE:
            return
    raise ValueError("Incomplete work pagination")


def _issue(row, scope):
    if "pull_request" in row or row["repository_url"] != "https://api.github.com/repos/" + scope["name"]:
        raise ValueError("Issue outside scope")
    return {"id": row["id"], "repository_id": scope["id"], "number": row["number"],
            "title": row["title"], "state": row["state"], "updated_at": row["updated_at"]}


def _pull(row, scope):
    if row["base"]["repo"]["id"] != scope["id"] or row["state"] not in ("open", "closed"):
        raise ValueError("Pull outside current scope")
    item = {"id": row["id"], "number": row["number"],
            "state": "merged" if row.get("merged_at") else row["state"],
            "head": row["head"]["sha"], "base": row["base"]["sha"], "updated_at": row["updated_at"]}
    # GitHub's merge_commit_sha for an open PR is a synthetic test merge.
    # Preserve legacy shape unless an actual merged PR was explicitly observed.
    if item["state"] == "merged":
        revision = row.get("merge_commit_sha")
        if type(revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", revision) or revision == "0"*40:
            raise ValueError("Merged pull lacks exact commit identity")
        item["merge_commit"] = revision
    return item


def collect(client, scope):
    """Complete open set plus explicit reads for tracked issues absent from it."""
    count = _identity(client, scope)
    base = "repos/" + scope["name"]
    issues = {}
    listed_pulls = set()
    listed_numbers = set()
    for row in _pages(client, base + "/issues?state=open&sort=created&direction=asc"):
        if row["state"] != "open":
            raise ValueError("Open work changed during pagination")
        if row["number"] in listed_numbers:
            raise ValueError("Duplicate work number")
        listed_numbers.add(row["number"])
        if "pull_request" in row:
            listed_pulls.add(row["number"])
        else:
            item = _issue(row, scope)
            issues[item["number"]] = item
    pulls = {}
    for row in _pages(client, base + "/pulls?state=open&sort=created&direction=asc"):
        if row["state"] != "open" or row["base"]["repo"]["id"] != scope["id"]:
            raise ValueError("Pull outside current scope")
        item = _pull(row, scope)
        if item["number"] in pulls or item["state"] != "open":
            raise ValueError("Pull membership changed")
        pulls[item["number"]] = item
    if listed_pulls != set(pulls) or len(listed_numbers) != count:
        raise ValueError("Incomplete or changed open work membership")
    for tracked in scope["tracked"]:
        number = tracked["number"]
        if type(number) is not int or number <= 0:
            raise ValueError("Invalid tracked issue number")
        if number not in issues:
            row = _issue(_get(client, f"{base}/issues/{number}"), scope)
            if row["number"] != number:
                raise ValueError("Tracked issue number changed")
            issues[number] = row
        if issues[number]["id"] != tracked["id"]:
            raise ValueError("Tracked issue identity changed")
    for tracked in scope.get("tracked_pulls", []):
        number = tracked["number"]
        if type(number) is not int or number <= 0:
            raise ValueError("Invalid tracked pull number")
        if number not in pulls:
            item = _pull(_get(client, f"{base}/pulls/{number}"), scope)
            if item["number"] != number:
                raise ValueError("Tracked pull number changed")
            pulls[number] = item
        if pulls[number]["id"] != tracked["id"]:
            raise ValueError("Tracked pull identity changed")
    if len(issues) + len(pulls) > MAX_WORK:
        raise ValueError("Work scope exceeds budget")
    if _identity(client, scope) != count:
        raise ValueError("Open work count changed during capture")
    if sum(row["state"] == "open" for row in issues.values()) + sum(row["state"] == "open" for row in pulls.values()) != count:
        raise ValueError("Open work changed during tracked reads")
    return {"id": scope["id"], "name": scope["name"],
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "refresh_id": scope.get("refresh_id"),
            "issues": sorted(issues.values(), key=lambda row: row["number"]),
            "pulls": sorted(pulls.values(), key=lambda row: row["number"])}


def collect_exact_issues(client, scope):
    """Read only hinted issue identities; never claim complete membership."""
    _identity(client, scope, check_count=False)
    base = "repos/" + scope["name"]
    rows = []
    for item in scope["tracked"]:
        number = item["number"]
        if type(number) is not int or number <= 0:
            raise ValueError("Invalid hinted number")
        row = _issue(_get(client, f"{base}/issues/{number}"), scope)
        if row["id"] != item["id"] or row["number"] != number:
            raise ValueError("Hinted issue identity changed")
        rows.append(row)
    return {"id": scope["id"], "name": scope["name"],
            "captured_at": datetime.now(timezone.utc).isoformat(), "issues": rows}


def collect_drive_issue(client, scope):
    """Fetch one explicitly selected issue, excluding PRs and all unrelated bodies."""
    _identity(client, scope, check_count=False)
    number = scope["number"]
    if type(number) is not int or not 0 < number < 2**53:
        raise ValueError("Invalid issue number")
    status, row = client.call("GET", f'repos/{scope["name"]}/issues/{number}')
    issue = None
    if status == 200:
        issue = _issue(row, scope)
        body = row.get("body") or ""
        if issue["number"] != number or type(body) is not str or len(body) > 16000:
            raise ValueError("Invalid selected issue")
        issue["body"] = body
    elif status != 404:
        raise ValueError("Exact issue read failed")
    return {**scope, "captured_at": datetime.now(timezone.utc).isoformat(), "issue": issue}
