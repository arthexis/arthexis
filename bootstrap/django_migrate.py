#!/usr/bin/python
"""Native Django migration adapter for a trusted, fenced standalone SQLite store."""

from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import re
import sqlite3
import stat
import sys
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

DOCUMENTATION = """
module: django_migrate
short_description: Plan, verify, or apply Django's native migration graph
description:
  - Run under the reviewed application's unprivileged Python environment.
  - Requires a stationary owner-controlled release and an externally held service fence.
  - Only a single existing standalone SQLite database is supported in this increment.
  - Check mode reads the native graph through a read-only SQLite connection.
version_added: "0.2.0"
author: Ansibler contributors
options:
  operation:
    type: str
    choices: [plan, migrate, verify]
    default: plan
    description: Native plan, migration, or read-only verification.
  resource:
    type: str
    required: true
    description: Logical store declared by the trusted controller.
  project_root:
    type: path
    required: true
    description: Canonical reviewed Django project root.
  settings_module:
    type: str
    required: true
    description: Reviewed dotted Django settings module within the project.
  database:
    type: path
    required: true
    description: Canonical existing SQLite file, matching Django settings.
  lock:
    type: path
    required: true
    description: Existing owner-only cooperative lock in the same private store directory.
  expected_plan_sha256:
    type: str
    description: Independently recorded native plan digest for apply.
  expected_database_sha256:
    type: str
    description: Independently recorded stopped database digest for apply.
  backup:
    type: path
    description: Independently retained standalone byte-exact backup for apply.
attributes:
  check_mode:
    support: full
    description: Plans using the read-only connection; does not run migrate.
"""
EXAMPLES = """
- name: Inspect the native graph
  ansibler.gway.django_migrate:
    operation: plan
    resource: app_store
    project_root: /opt/example/release
    settings_module: example.settings
    database: /var/lib/example/db.sqlite3
    lock: /var/lib/example/migration.lock
  no_log: true
"""
RETURN = """
state:
  type: str
  description: pending, ready, migrated, blocked, or uncertain.
  returned: always
plan_sha256:
  type: str
  description: Digest of native graph targets, applied and pending migrations.
  returned: success
database_sha256:
  type: str
  description: Digest of the standalone database observed before or after the operation.
  returned: success
pending:
  type: int
  description: Number of forward migrations remaining.
  returned: success
"""

HEX = r"[a-f0-9]{64}"
MAX_MIGRATIONS = 10000


def require(ok: bool) -> None:
    if not ok:
        raise ValueError("django_contract")


def approved_path(raw: str, *, directory: bool = False) -> Path:
    path = Path(raw)
    require(path.is_absolute() and path.resolve(strict=True) == path)
    info = path.lstat()
    require(info.st_uid in (0, os.geteuid()) and not info.st_mode & 0o022)
    if directory:
        require(stat.S_ISDIR(info.st_mode))
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return path


def private_file(raw: str) -> Path:
    path = approved_path(raw)
    root = path.parent.lstat()
    require(
        root.st_uid == os.geteuid()
        and stat.S_ISDIR(root.st_mode)
        and stat.S_IMODE(root.st_mode) == 0o700
        and path.lstat().st_uid == os.geteuid()
        and not path.lstat().st_mode & 0o077
    )
    return path


def image(path: Path, *, integrity: bool = False) -> str:
    info = path.lstat()
    require(info.st_size >= 100)
    require(all(not os.path.lexists(f"{path}{ext}") for ext in ("-wal", "-shm", "-journal")))
    with path.open("rb") as stream:
        header = stream.read(20)
        require(header.startswith(b"SQLite format 3\0") and header[18:20] == b"\x01\x01")
        stream.seek(0)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.lstat()
    require(
        (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
        == (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    )
    if integrity:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0)) as db:
            require(db.execute("PRAGMA quick_check").fetchall() == [("ok",)])
            require(db.execute("PRAGMA foreign_key_check").fetchone() is None)
    return digest


def plan(connection: Any) -> tuple[str, int]:
    executor = importlib.import_module("django.db.migrations.executor").MigrationExecutor(
        connection
    )
    executor.loader.check_consistent_history(connection)
    require(not executor.loader.detect_conflicts())
    targets = sorted(executor.loader.graph.leaf_nodes())
    pending = executor.migration_plan(targets)
    require(not any(backward for _, backward in pending))
    applied = sorted(executor.loader.applied_migrations)
    nodes = sorted(executor.loader.graph.nodes)
    require(max(len(nodes), len(pending), len(applied)) <= MAX_MIGRATIONS)
    graph = [
        (key, sorted(parent.key for parent in executor.loader.graph.node_map[key].parents))
        for key in nodes
    ]
    data = json.dumps(
        {
            "graph": graph,
            "targets": targets,
            "applied": applied,
            "pending": [(migration.app_label, migration.name) for migration, _ in pending],
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    return hashlib.sha256(data).hexdigest(), len(pending)


class Migration:
    def __init__(self, params: dict[str, Any]):
        self.params = params
        self.started = False

    def run(self, check: bool) -> dict[str, object]:
        p = self.params
        require(os.geteuid() != 0)
        require(bool(re.fullmatch(r"[a-z][a-z0-9_]{0,62}", p["resource"])))
        require(p["operation"] in ("plan", "migrate", "verify"))
        root = approved_path(p["project_root"], directory=True)
        settings_name = p["settings_module"]
        require(bool(re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){0,7}", settings_name)))
        settings_path = root.joinpath(*settings_name.split(".")).with_suffix(".py")
        approved_path(str(settings_path))
        require(os.environ.get("DJANGO_SETTINGS_MODULE", settings_name) == settings_name)
        database = private_file(p["database"])
        lock = private_file(p["lock"])
        require(lock.parent == database.parent and lock != database)
        # All writers must already be quiesced by the owner. This lease only
        # serializes cooperative adapter calls; it cannot attest systemd state.
        with lock.open("rb") as lease:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return self._run(check, root, settings_name, database)

    def _run(
        self, check: bool, root: Path, settings_name: str, database: Path
    ) -> dict[str, object]:
        p = self.params
        before = image(database, integrity=True)
        sys.path.insert(0, str(root))
        sys.dont_write_bytecode = True
        os.environ["DJANGO_SETTINGS_MODULE"] = settings_name
        settings = importlib.import_module("django.conf").settings
        config = settings.DATABASES
        require(set(config) == {"default"} and not settings.DATABASE_ROUTERS)
        db = config["default"]
        require(
            db["ENGINE"] == "django.db.backends.sqlite3"
            and Path(db["NAME"]) == database
            and not db.get("OPTIONS")
        )
        # Protect initial application loading and planning even in apply mode.
        # Application code still must be trusted and startup hooks side-effect free.
        db["NAME"] = database.as_uri() + "?mode=ro"
        db["OPTIONS"] = {"uri": True, "timeout": 0}
        django = importlib.import_module("django")
        django.setup()
        connection = importlib.import_module("django.db").connections["default"]
        try:
            digest, count = plan(connection)
            connection.close()
            require(image(database) == before)
            report: dict[str, object] = {
                "state": "pending" if count else "ready",
                "changed": False,
                "plan_sha256": digest,
                "database_sha256": before,
                "pending": count,
            }
            operation = "plan" if check else p["operation"]
            if operation == "verify":
                require(count == 0)
            if operation != "migrate":
                # Ansible check mode predicts change for an apply request only.
                report["changed"] = check and p["operation"] == "migrate" and count > 0
                return report
            require(
                bool(re.fullmatch(HEX, p.get("expected_plan_sha256") or ""))
                and bool(re.fullmatch(HEX, p.get("expected_database_sha256") or ""))
                and p["expected_plan_sha256"] == digest
                and p["expected_database_sha256"] == before
            )
            if not count:
                return report
            backup = private_file(p["backup"] or "")
            require(backup != database and image(backup, integrity=True) == before)
            require(image(database) == before)
            # The pinned and previously observed graph is executed through
            # Django itself, including framework-defined migration signals.
            connection.settings_dict["NAME"] = str(database)
            connection.settings_dict["OPTIONS"] = {"timeout": 0}
            self.started = True
            importlib.import_module("django.core.management").call_command(
                "migrate", database="default", interactive=False, verbosity=0
            )
            new_digest, remaining = plan(connection)
            connection.close()
            require(remaining == 0)
            after = image(database, integrity=True)
            require(image(backup) == before)
            return {
                "state": "migrated",
                "changed": True,
                "plan_sha256": new_digest,
                "database_sha256": after,
                "pending": 0,
            }
        finally:
            connection.close()


def main() -> None:
    from ansible.module_utils.basic import AnsibleModule  # type: ignore[import-untyped]

    module = AnsibleModule(
        argument_spec={
            "operation": {
                "type": "str",
                "choices": ["plan", "migrate", "verify"],
                "default": "plan",
            },
            "resource": {"type": "str", "required": True},
            "project_root": {"type": "path", "required": True},
            "settings_module": {"type": "str", "required": True},
            "database": {"type": "path", "required": True},
            "lock": {"type": "path", "required": True},
            "expected_plan_sha256": {"type": "str"},
            "expected_database_sha256": {"type": "str"},
            "backup": {"type": "path"},
        },
        supports_check_mode=True,
    )
    migration = Migration(module.params)
    try:
        # No migration output, app settings, SQL, or exception text in receipts.
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = migration.run(module.check_mode)
    except Exception:
        module.fail_json(
            changed=migration.started,
            state="uncertain" if migration.started else "blocked",
            msg="django migration requires reconciliation"
            if migration.started
            else "django migration refused",
        )
    module.exit_json(**result)


if __name__ == "__main__":
    main()
