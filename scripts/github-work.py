"""Shared scoped GitHub work reads; never retain bodies, comments or diffs."""
from datetime import datetime, timezone
import re

MAX_WORK = 1000
PAGE = 50


def _get(client, path):
    status, data = client.call("GET", path)
    if status != 200:
        raise ValueError("GitHub work read failed")
    return data


def _identity(client, scope):
    if (type(scope["id"]) is not int or not 0 < scope["id"] < 2**53
            or not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", scope["name"])):
        raise ValueError("Invalid repository scope")
    for path in (f'repositories/{scope["id"]}', f'repos/{scope["name"]}'):
        data = _get(client, path)
        if data.get("id") != scope["id"] or data.get("full_name") != scope["name"]:
            raise ValueError("Repository identity changed")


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


def collect(client, scope):
    """Complete open set plus explicit reads for tracked issues absent from it."""
    _identity(client, scope)
    base = "repos/" + scope["name"]
    issues = {}
    for row in _pages(client, base + "/issues?state=open&sort=created&direction=asc"):
        if row["state"] != "open":
            raise ValueError("Open work changed during pagination")
        if "pull_request" not in row:
            item = _issue(row, scope)
            issues[item["number"]] = item
    pulls = []
    for row in _pages(client, base + "/pulls?state=open&sort=created&direction=asc"):
        if row["state"] != "open" or row["base"]["repo"]["id"] != scope["id"]:
            raise ValueError("Pull outside current scope")
        pulls.append({"id": row["id"], "number": row["number"]})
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
    if len(issues) + len(pulls) > MAX_WORK:
        raise ValueError("Work scope exceeds budget")
    _identity(client, scope)
    return {"id": scope["id"], "name": scope["name"],
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "issues": sorted(issues.values(), key=lambda row: row["number"]),
            "open_pulls": sorted(pulls, key=lambda row: row["number"])}
