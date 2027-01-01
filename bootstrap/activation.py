"""Durable local release activation primitives for installed consumers.

The product supplies its reviewed service stop, migration, verification and
start hooks. This helper owns the pending marker, fence and publication
boundary; it never executes a shell, contacts a remote service or retries.
"""

from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Callable
from pathlib import Path

from bootstrap.sqlite_reservation import sync_directory


class ActivationError(RuntimeError):
    """A fixed-code local activation refusal."""


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ActivationError(code)


def private_directory(path: Path) -> None:
    info = path.lstat()
    require(
        path.is_absolute()
        and path.resolve(strict=True) == path
        and stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.geteuid()
        and not info.st_mode & 0o022,
        "activation_directory",
    )


def exclusive_record(path: Path, content: bytes) -> None:
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb"
    ) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(path.parent)


def checked_record(path: Path) -> bytes:
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1,
            "activation_record",
        )
        require(os.path.samestat(info, path.lstat()), "activation_record")
        data = stream.read()
        require(os.path.samestat(info, path.lstat()), "activation_record")
        return data


class Activation:
    """One activation attempt, with no automatic replay of an interrupted attempt."""

    def __init__(
        self,
        root: Path,
        evidence: Path,
        revision: str,
        target: Path,
        *,
        controller: tuple[str, str] | None = None,
    ):
        private_directory(root)
        private_directory(evidence)
        require(stat.S_IMODE(evidence.stat().st_mode) == 0o700, "activation_evidence")
        require(re.fullmatch(r"[a-f0-9]{40}", revision) is not None, "activation_revision")
        require(
            target.is_absolute()
            and target.resolve(strict=True) == target
            and target.is_dir()
            and target.is_relative_to(root / "releases" / revision),
            "activation_target",
        )
        private_directory(target)
        if controller is not None:
            require(
                controller[0] in ("installed", "bundled")
                and re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", controller[1]) is not None,
                "activation_controller",
            )
        self.controller = controller
        self.root = root
        self.evidence = evidence
        self.revision = revision
        self.target = target
        self.pending = root / ".activation-pending"
        self.gate = root / ".writer-fence"
        self.pointer = root / "current"
        self.staging = root / ".current-next"
        self.previous: str | None = None
        self.record = b""
        self.backup_recorded = False
        self.started = False
        self.reopening = False
        self.finished = False

    def begin(self) -> None:
        require(not self.started, "activation_started")
        require(
            not any(os.path.lexists(p) for p in (self.pending, self.gate, self.staging)),
            "activation_pending",
        )
        if os.path.lexists(self.pointer):
            require(self.pointer.is_symlink(), "activation_pointer")
            previous = self.pointer.resolve(strict=True)
            require(previous.is_relative_to(self.root / "releases"), "activation_pointer")
            private_directory(previous)
            self.previous = str(previous)
        data: dict[str, object] = {"previous": self.previous, "target": str(self.target)}
        if self.controller is not None:
            data["controller"] = {"source": self.controller[0], "core": self.controller[1]}
        self.record = json.dumps(data).encode()
        exclusive_record(self.pending, self.record)
        exclusive_record(self.gate, (self.revision + "\n").encode())
        self.started = True

    def check(self) -> None:
        require(self.started and not self.finished, "activation_state")
        require(checked_record(self.pending) == self.record, "activation_record_changed")
        require(checked_record(self.gate) == (self.revision + "\n").encode(), "activation_gate")

    def record_backup(self, snapshot: Path | None) -> None:
        self.check()
        require(not self.reopening and not self.backup_recorded, "activation_backup")
        require(self.previous is None or snapshot is not None, "activation_backup")
        if snapshot is not None:
            require(snapshot.parent == self.evidence, "activation_backup")
            info = snapshot.lstat()
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_nlink == 1,
                "activation_backup",
            )
        extra = (
            "\n"
            + json.dumps(
                {"backup": str(snapshot) if snapshot else None, "evidence": str(self.evidence)}
            )
        ).encode()
        with os.fdopen(
            os.open(self.pending, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW), "wb"
        ) as stream:
            stream.write(extra)
            stream.flush()
            os.fsync(stream.fileno())
        self.record += extra
        self.backup_recorded = True
        self.check()

    def point(self, target: str | None) -> None:
        self.check()
        require(target in (self.previous, str(self.target)), "activation_pointer")
        require(not os.path.lexists(self.staging), "activation_pointer_pending")
        require(
            not os.path.lexists(self.pointer) or self.pointer.is_symlink(), "activation_pointer"
        )
        if target is None:
            self.pointer.unlink(missing_ok=True)
        else:
            self.staging.symlink_to(target)
            os.replace(self.staging, self.pointer)
        sync_directory(self.root)

    def reopen(self) -> None:
        """Irreversible boundary. Any subsequent failure must retain custody."""
        self.check()
        require(not self.reopening, "activation_reopened")
        self.reopening = True
        self.gate.unlink()
        sync_directory(self.root)

    def refence(self) -> None:
        if self.reopening and not os.path.lexists(self.gate):
            exclusive_record(self.gate, (self.revision + "\n").encode())

    def finish(self, *, rolled_back: bool = False) -> None:
        require(self.started and self.reopening and not self.finished, "activation_state")
        require(not os.path.lexists(self.gate), "activation_gate")
        require(checked_record(self.pending) == self.record, "activation_record_changed")
        destination = self.evidence / ("rolled-back.json" if rolled_back else "activated.json")
        # Evidence can be on a separate filesystem. Publish exclusively and
        # durably before removing the pending marker. Interrupted publication
        # leaves the pending marker for explicit reconciliation.
        exclusive_record(destination, self.record)
        self.pending.unlink()
        sync_directory(self.root)
        self.finished = True


def activate(
    attempt: Activation,
    *,
    stop: Callable[[], None],
    observe_stopped: Callable[[], None],
    prepare: Callable[[Activation], None],
    promote: Callable[[], None],
    verify_candidate: Callable[[], None],
    start_and_verify: Callable[[], None],
    restore_before_reopen: Callable[[], None],
    restart_previous: Callable[[], None],
) -> None:
    """Run local hooks synchronously while holding a durable writer-start gate.

    Prepare must not mutate the live store; it records independently verified
    custody. Promote is the first live mutation. Hooks must implement actual
    resource-specific fencing and restore only a store they changed. Restore
    is only legal before reopening writers, after a fresh observation.
    An uncertain or interrupted operation leaves its pending marker intact.
    """
    attempt.begin()
    promoting = False
    try:
        stop()
        observe_stopped()
        prepare(attempt)
        require(attempt.backup_recorded, "activation_backup")
        observe_stopped()
        promoting = True
        promote()
        observe_stopped()
        verify_candidate()
        attempt.point(str(attempt.target))
        attempt.reopen()
        start_and_verify()
        attempt.finish()
    except Exception:
        if attempt.reopening:
            attempt.refence()
            stop()
            # Never restore a snapshot after a writer may have started.
            raise
        stop()
        observe_stopped()
        if promoting:
            restore_before_reopen()
        attempt.point(attempt.previous)
        attempt.reopen()
        try:
            restart_previous()
            attempt.finish(rolled_back=True)
        except Exception:
            attempt.refence()
            stop()
            raise
        raise
