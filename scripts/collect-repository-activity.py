#!/usr/bin/env python3
"""Read bounded GitHub activity through the operator's existing gh login."""
import argparse
from datetime import datetime, timezone
import json
import re
import subprocess
import sys

PAGE = 20
MAX_PAGES = 5


def graphql(query):
    result = subprocess.run(["gh", "api", "graphql", "-f", f"query={query}"],
                            capture_output=True, text=True, check=True, timeout=30)
    data = json.loads(result.stdout)
    if data.get("errors") or not isinstance(data.get("data"), dict):
        raise ValueError("GitHub query incomplete.")
    return data["data"]


def merges(after=None):
    cursor = "" if after is None else ",after:" + json.dumps(after)
    return ("merged:pullRequests(states:MERGED,baseRefName:\"main\",first:"
            f"{PAGE}{cursor},orderBy:{{field:UPDATED_AT,direction:DESC}})"
            "{nodes{number mergedAt updatedAt} pageInfo{hasNextPage endCursor}}")


def stamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def latest_merge(page, best=None):
    nodes = page["nodes"]
    for row in nodes:
        if row["mergedAt"] is None or stamp(row["updatedAt"]) < stamp(row["mergedAt"]):
            raise ValueError("Invalid merge observation.")
        if best is None or (stamp(row["mergedAt"]), row["number"]) > (stamp(best["mergedAt"]), best["number"]):
            best = row
    more = page["pageInfo"]["hasNextPage"]
    complete = not more or bool(nodes and best and stamp(nodes[-1]["updatedAt"]) < stamp(best["mergedAt"]))
    return best, complete


def collect(names):
    output = []
    for offset in range(0, len(names), 6):
        batch = names[offset:offset+6]
        fields = []
        for i, full_name in enumerate(batch):
            owner, name = full_name.split("/")
            fields.append(f"r{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(name)})"
                          "{databaseId nameWithOwner defaultBranchRef{name}"
                          ' ref(qualifiedName:"refs/heads/main"){name}'
                          " issues(states:OPEN){totalCount} pullRequests(states:OPEN){totalCount} "
                          + merges() + "}")
        response = graphql("query {" + " ".join(fields) + "}")
        for i, name in enumerate(batch):
            data = response[f"r{i}"]
            if not data or data["nameWithOwner"].lower() != name.lower():
                raise ValueError("Repository identity changed.")
            page = data["merged"]
            best, complete = latest_merge(page)
            for _ in range(MAX_PAGES-1):
                if complete:
                    break
                owner, short = name.split("/")
                query = (f"query {{repository(owner:{json.dumps(owner)},name:{json.dumps(short)})"
                         "{" + merges(page["pageInfo"]["endCursor"]) + "}}")
                page = graphql(query)["repository"]["merged"]
                best, complete = latest_merge(page, best)
            output.append({"external_id":data["databaseId"],"name":data["nameWithOwner"],
                "captured_at":datetime.now(timezone.utc).isoformat(),
                "default_branch":(data["defaultBranchRef"] or {}).get("name"),
                "main_exists":data["ref"] is not None,
                "open_prs":data["pullRequests"]["totalCount"],"open_issues":data["issues"]["totalCount"],
                "last_merge":best["mergedAt"] if best else None,"last_merge_pr":best["number"] if best else None,
                "merge_complete":complete})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repositories", nargs="+")
    args = parser.parse_args()
    names = args.repositories
    if (len(names) > 200 or len({n.lower() for n in names}) != len(names)
            or not all(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", n) for n in names)):
        parser.error("Expected unique owner/name repository identifiers, maximum 200.")
    try:
        print(json.dumps(collect(names), ensure_ascii=False, separators=(",", ":")))
    except (KeyError, ValueError, TypeError, subprocess.SubprocessError):
        print("GitHub observation failed; no snapshot emitted.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
