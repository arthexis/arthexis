"""Run the exact native module cores on an isolated candidate, not the live DB.

The consumer vendors this script next to the reviewed django_migrate.py and
sqlite_snapshot.py module sources. The app Python need not have Ansible.
The root-side caller continues to hold the live-store SQLite reservation.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any


def exclusive_json(path: Path, data: dict[str, object]) -> None:
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w"
    ) as output:
        json.dump(data, output, sort_keys=True)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(args: argparse.Namespace) -> None:
    # The sibling modules are the exact collection source files, not a
    # parallel implementation. They import Ansible only in their entrypoints.
    migrate = importlib.import_module("django_migrate")
    snapshot = importlib.import_module("sqlite_snapshot")
    database = Path(args.database)
    if os.geteuid() == 0:
        raise ValueError("candidate_owner")
    params: dict[str, Any] = {
        "resource": args.resource,
        "project_root": args.project,
        "settings_module": args.settings,
        "database": str(database),
        "lock": str(database.parent / "migration.lock"),
        "operation": args.operation,
    }
    plan_path = database.parent / "migration-plan.json"
    backup = database.parent / "migration-before.sqlite3"
    verified = database.parent / "migration-verified.json"
    lock = Path(params["lock"])
    if args.operation == "plan":
        if args.fresh:
            # A new private empty SQLite file, never an existing live file.
            parent = database.parent
            if not parent.is_absolute() or parent.resolve(strict=True) != parent:
                raise ValueError("candidate_path")
            if parent.stat().st_uid != os.geteuid() or parent.stat().st_mode & 0o077:
                raise ValueError("candidate_owner")
            fd = os.open(database, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            os.close(fd)
            with closing(sqlite3.connect(database)) as db:
                db.execute("VACUUM")
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        plan: dict[str, Any] = migrate.Migration(params).run(False)
        if plan["pending"]:
            result = snapshot.Snapshot(
                {
                    "resource": args.resource,
                    "database": str(database),
                    "backup": str(backup),
                    "lock": str(lock),
                    "expected_database_sha256": plan["database_sha256"],
                    "operation": "backup",
                }
            ).run(False)
            if result["state"] != "backup_verified":
                raise ValueError("candidate_backup")
        exclusive_json(plan_path, plan)
        return
    if args.fresh:
        raise ValueError("candidate_operation")
    # private_file also confirms canonical owner and regular file.
    plan = json.loads(migrate.private_file(str(plan_path)).read_text())
    if (
        type(plan.get("pending")) is not int
        or plan["pending"] < 0
        or not all(
            re.fullmatch(r"[a-f0-9]{64}", plan.get(key, ""))
            for key in ("plan_sha256", "database_sha256")
        )
    ):
        raise ValueError("candidate_plan")
    if args.operation == "apply":
        params.update(
            operation="migrate",
            expected_plan_sha256=plan["plan_sha256"],
            expected_database_sha256=plan["database_sha256"],
            backup=str(backup),
        )
        result = migrate.Migration(params).run(False)
        exclusive_json(database.parent / "migration-applied.json", result)
        return
    applied = json.loads(
        migrate.private_file(str(database.parent / "migration-applied.json")).read_text()
    )
    result = migrate.Migration({**params, "operation": "verify"}).run(False)
    if (
        applied["pending"]
        or result["pending"]
        or applied["plan_sha256"] != result["plan_sha256"]
    ):
        raise ValueError("candidate_graph_drift")
    if plan["pending"]:
        snapshot.Snapshot(
            {
                "resource": args.resource,
                "database": str(database),
                "backup": str(backup),
                "lock": str(lock),
                "expected_database_sha256": plan["database_sha256"],
                "operation": "verify",
            }
        ).run(False)
    exclusive_json(verified, result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "apply", "verify"))
    parser.add_argument("--resource", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--settings", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    try:
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            run(args)
    except Exception:
        print("candidate migration refused; retain private evidence", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
