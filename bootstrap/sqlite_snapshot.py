#!/usr/bin/python
"""Durable byte-exact backup of a quiesced, standalone SQLite image."""

from __future__ import annotations

import fcntl
import hashlib
import os
import re
import shutil
import stat
from pathlib import Path
from typing import Any, BinaryIO

DOCUMENTATION = """
module: sqlite_snapshot
short_description: Retain a durable byte-exact backup of a fenced standalone SQLite image
description:
  - The local controller must already have stopped all writers, independently verified the database and retained its digest.
  - Only a private standalone DELETE-journal image is supported. Refuse WAL, SHM and rollback sidecars.
  - Does not create or restore a database, run SQL, discover services, or authorize release activation.
version_added: '0.3.0'
author: Ansibler contributors
options:
  operation:
    type: str
    choices: [plan, backup, verify]
    default: plan
    description: Observe, retain, or verify the pinned before image.
  resource:
    type: str
    required: true
    description: Logical store whose backup is retained.
  database:
    type: path
    required: true
    description: Canonical owner-private standalone SQLite database.
  backup:
    type: path
    required: true
    description: Canonical owner-private destination, never overwritten.
  lock:
    type: path
    required: true
    description: Existing same-store cooperative writer lock.
  expected_database_sha256:
    type: str
    required: true
    description: Independently observed database digest before the backup.
attributes:
  check_mode:
    support: full
"""
EXAMPLES = """
- name: Retain the independently verified stopped image
  ansibler.gway.sqlite_snapshot:
    operation: backup
    resource: application
    database: /private/store/db.sqlite3
    backup: /private/custody/before.sqlite3
    lock: /private/store/migration.lock
    expected_database_sha256: '{{ observed_database_digest }}'
  no_log: true
"""
RETURN = """
state:
  type: str
  description: planned, backup_verified, blocked or uncertain.
  returned: always
backup_sha256:
  type: str
  description: Byte-exact verified backup digest.
  returned: success
"""


def require(ok: bool) -> None:
    if not ok:
        raise ValueError("snapshot_contract")


def destination(raw: str) -> Path:
    path = Path(raw)
    require(path.is_absolute() and path.parent.resolve(strict=True) == path.parent)
    parent = path.parent.lstat()
    require(
        parent.st_uid == os.geteuid()
        and stat.S_ISDIR(parent.st_mode)
        and stat.S_IMODE(parent.st_mode) == 0o700
    )
    require(path.name not in ("", ".", ".."))
    return path


def private(path: Path) -> os.stat_result:
    require(path.resolve(strict=True) == path)
    info = path.lstat()
    require(
        info.st_uid == os.geteuid()
        and stat.S_ISREG(info.st_mode)
        and info.st_nlink == 1
        and not info.st_mode & 0o077
    )
    return info


def identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def sidecars_absent(path: Path) -> None:
    require(
        all(not os.path.lexists(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal"))
    )


def digest(path: Path, copy: BinaryIO | None = None) -> str:
    info = private(path)
    require(info.st_size >= 100)
    sidecars_absent(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        require(identity(os.fstat(f.fileno())) == identity(info))
        header = f.read(20)
        require(header.startswith(b"SQLite format 3\0") and header[18:20] == b"\x01\x01")
        f.seek(0)
        h = hashlib.sha256()
        count = 0
        while chunk := f.read(1024 * 1024):
            count += len(chunk)
            require(count <= info.st_size)
            h.update(chunk)
            if copy is not None:
                require(copy.write(chunk) == len(chunk))
        require(count == info.st_size and identity(os.fstat(f.fileno())) == identity(info))
    require(identity(private(path)) == identity(info))
    sidecars_absent(path)
    return h.hexdigest()


def sync_parent(path: Path) -> None:
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Snapshot:
    def __init__(self, params: dict[str, Any]):
        self.params = params
        self.started = False

    def run(self, check: bool) -> dict[str, object]:
        p = self.params
        require(os.geteuid() != 0)
        require(bool(re.fullmatch(r"[a-z][a-z0-9_]{0,62}", p["resource"])))
        expected = p["expected_database_sha256"]
        require(bool(re.fullmatch(r"[a-f0-9]{64}", expected)))
        require(p["operation"] in ("plan", "backup", "verify"))
        database, backup, lock = (destination(p[key]) for key in ("database", "backup", "lock"))
        require(len({database, backup, lock}) == 3 and lock.parent == database.parent)
        info = private(lock)
        with os.fdopen(
            os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as lease:
            require(identity(os.fstat(lease.fileno())) == identity(info))
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if p["operation"] == "verify":
                require(digest(backup) == expected)
                return {"state": "backup_verified", "backup_sha256": expected, "changed": False}
            require(digest(database) == expected)
            exists = os.path.lexists(backup)
            if exists:
                require(digest(backup) == expected)
            if check or p["operation"] == "plan":
                return {
                    "state": "planned",
                    "backup_sha256": expected if exists else None,
                    "changed": check and p["operation"] == "backup" and not exists,
                }
            if not exists:
                require(shutil.disk_usage(backup.parent).free >= private(database).st_size)
                sidecars_absent(backup)
                fd = os.open(
                    backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
                )
                self.started = True
                with os.fdopen(fd, "wb") as stream:
                    require(digest(database, stream) == expected)
                    stream.flush()
                    os.fsync(stream.fileno())
            else:
                # A same-byte existing backup can be independently rechecked;
                # never overwrite or delete a different/partial destination.
                with os.fdopen(os.open(backup, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
                    os.fsync(stream.fileno())
            sync_parent(backup)
            require(digest(backup) == expected and digest(database) == expected)
            return {
                "state": "backup_verified",
                "backup_sha256": expected,
                "changed": not exists,
            }


def main() -> None:
    from ansible.module_utils.basic import AnsibleModule  # type: ignore[import-untyped]

    module = AnsibleModule(
        argument_spec={
            "operation": {
                "type": "str",
                "choices": ["plan", "backup", "verify"],
                "default": "plan",
            },
            "resource": {"type": "str", "required": True},
            "database": {"type": "path", "required": True},
            "backup": {"type": "path", "required": True},
            "lock": {"type": "path", "required": True},
            "expected_database_sha256": {"type": "str", "required": True},
        },
        supports_check_mode=True,
    )
    snapshot = Snapshot(module.params)
    try:
        result = snapshot.run(module.check_mode)
    except Exception:
        module.fail_json(
            changed=snapshot.started,
            state="uncertain" if snapshot.started else "blocked",
            msg="snapshot requires reconciliation" if snapshot.started else "snapshot refused",
        )
    module.exit_json(**result)


if __name__ == "__main__":
    main()
