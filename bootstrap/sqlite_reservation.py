"""Owner-controlled, continuous SQLite reservation for copy-and-promote lifecycles.

The caller owns the durable service-start gate, service quiescence, and rollback.
Use one instance for a clean standalone DELETE-mode database. Never open or
close another descriptor on the live inode in this process while reserved.
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import sqlite3
import stat
from pathlib import Path
from types import TracebackType
from typing import IO

CHUNK = 1024 * 1024


class ReservationError(RuntimeError):
    """Only fixed operational error codes are safe to disclose."""


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ReservationError(code)


def identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def standalone(path: Path, owner: int) -> os.stat_result:
    info = path.lstat()
    parent = path.parent.lstat()
    require(
        path.is_absolute()
        and path.resolve(strict=True) == path
        and stat.S_ISDIR(parent.st_mode)
        and parent.st_uid == owner
        and stat.S_IMODE(parent.st_mode) == 0o700
        and stat.S_ISREG(info.st_mode)
        and info.st_uid == owner
        and stat.S_IMODE(info.st_mode) == 0o600
        and info.st_nlink == 1
        and info.st_size >= 100,
        "store_identity",
    )
    require(
        not any(os.path.lexists(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal")),
        "store_sidecars",
    )
    return info


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sha256_file(path: Path) -> str:
    """Only for a separate, closed custody file (not the live reserved inode)."""
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class SQLiteReservation:
    def __init__(self, database: Path, owner: int):
        self.database = database
        self.owner = owner
        self.fd: int | None = None
        self.connection: sqlite3.Connection | None = None
        self.original: tuple[int, ...] | None = None
        self.source_sha256: str | None = None
        self.replaced = False

    def __enter__(self) -> SQLiteReservation:
        try:
            first = standalone(self.database, self.owner)
            # This must precede SQLite's locks. Closing a second descriptor
            # while holding process-level POSIX record locks can release them.
            self.fd = os.open(self.database, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            require(identity(os.fstat(self.fd)) == identity(first), "store_identity")
            header = os.pread(self.fd, 20, 0)
            require(
                header.startswith(b"SQLite format 3\0") and header[18:20] == b"\x01\x01",
                "store_format",
            )
            self.connection = sqlite3.connect(
                self.database.as_uri() + "?mode=rw", uri=True, timeout=0, isolation_level=None
            )
            require(
                self.connection.execute("PRAGMA journal_mode").fetchone() == ("delete",),
                "store_format",
            )
            # An exclusive read transaction prevents competing SQLite readers
            # and writers; no application SQL or data mutation occurs here.
            self.connection.execute("BEGIN EXCLUSIVE")
            self.original = identity(standalone(self.database, self.owner))
            require(self.original == identity(first), "store_drift")
            pages = self.connection.execute("PRAGMA page_count").fetchone()[0]
            page_size = self.connection.execute("PRAGMA page_size").fetchone()[0]
            require(pages * page_size == self.original[2], "store_format")
            self.source_sha256 = self._hash()
            self.verify()
            return self
        except sqlite3.Error:
            self._close()
            raise ReservationError("writer_reservation_unavailable") from None
        except BaseException:
            self._close()
            raise

    def _close(self) -> None:
        try:
            if self.connection is not None:
                self.connection.close()  # An unmodified exclusive transaction rolls back.
        finally:
            self.connection = None
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._close()

    def _hash(self, output: IO[bytes] | None = None) -> str:
        fd, baseline, conn = self.fd, self.original, self.connection
        require(
            fd is not None
            and baseline is not None
            and conn is not None
            and conn.in_transaction
            and not self.replaced,
            "reservation_lost",
        )
        assert fd is not None and baseline is not None  # narrowed by require
        require(identity(os.fstat(fd)) == baseline, "store_drift")
        h = hashlib.sha256()
        for offset in range(0, baseline[2], CHUNK):
            amount = min(CHUNK, baseline[2] - offset)
            data = os.pread(fd, amount, offset)
            require(len(data) == amount, "store_drift")
            h.update(data)
            if output is not None:
                require(output.write(data) == amount, "snapshot_write")
        require(identity(os.fstat(fd)) == baseline, "store_drift")
        return h.hexdigest()

    def verify(self) -> None:
        require(self.original == identity(standalone(self.database, self.owner)), "store_drift")
        require(
            self.source_sha256 is not None and self._hash() == self.source_sha256, "store_drift"
        )
        require(self.original == identity(standalone(self.database, self.owner)), "store_drift")

    def snapshot(self, destination: Path) -> str:
        """Retain byte-exact custody, never replace or delete prior evidence."""
        self.verify()
        parent = destination.parent.lstat()
        require(
            destination.is_absolute()
            and destination.parent.resolve(strict=True) == destination.parent
            and stat.S_ISDIR(parent.st_mode)
            and parent.st_uid == os.geteuid()
            and stat.S_IMODE(parent.st_mode) == 0o700,
            "snapshot_identity",
        )
        assert self.original is not None
        require(
            shutil.disk_usage(destination.parent).free >= self.original[2], "snapshot_space"
        )
        with os.fdopen(
            os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
            "wb",
        ) as output:
            checksum = self._hash(output)
            require(checksum == self.source_sha256, "store_drift")
            output.flush()
            os.fsync(output.fileno())
        sync_directory(destination.parent)
        require(sha256_file(destination) == checksum, "snapshot_mismatch")
        self.verify()
        return checksum

    def no_foreign_handles(self, proc: Path = Path("/proc")) -> None:
        """Reject any observed external open handle on the reserved inode."""
        assert self.original is not None
        require(proc.is_dir(), "holder_observation_unavailable")
        own_pid = str(os.getpid())
        try:
            for process in proc.iterdir():
                if (
                    not process.name.isascii()
                    or not process.name.isdigit()
                    or process.name == own_pid
                ):
                    continue
                try:
                    for fd in (process / "fd").iterdir():
                        try:
                            info = fd.stat()
                        except OSError as error:
                            if error.errno in (errno.ENOENT, errno.ESRCH):
                                continue
                            raise
                        require(
                            (info.st_dev, info.st_ino) != self.original[:2],
                            "foreign_store_handle",
                        )
                except OSError as error:
                    if error.errno in (errno.ENOENT, errno.ESRCH):
                        continue
                    raise
        except OSError:
            raise ReservationError("holder_observation_unavailable") from None

    def promote(
        self, candidate: Path, expected_sha256: str, *, proc: Path = Path("/proc")
    ) -> None:
        """Atomically promote a verified same-directory candidate under the reservation.

        The caller must maintain its durable service-start gate through return,
        independent health/readback, and the explicit writer reopening boundary.
        An arbitrary root process ignoring the owner's gate is out of scope.
        """
        require(
            candidate.parent == self.database.parent and candidate != self.database,
            "candidate_identity",
        )
        staged = standalone(candidate, self.owner)
        require(
            sha256_file(candidate) == expected_sha256
            and identity(standalone(candidate, self.owner)) == identity(staged),
            "candidate_mismatch",
        )
        self.verify()
        self.no_foreign_handles(proc)
        require(self.original == identity(standalone(self.database, self.owner)), "store_drift")
        os.replace(candidate, self.database)
        self.replaced = True
        sync_directory(self.database.parent)
        require(
            os.path.samestat(staged, standalone(self.database, self.owner)),
            "candidate_identity",
        )
        # The raw descriptor and SQLite transaction still refer to the old
        # inode. Do not open/close it through the live path before __exit__.
        assert self.fd is not None and self.original is not None
        require(identity(os.fstat(self.fd))[:3] == self.original[:3], "store_identity")
