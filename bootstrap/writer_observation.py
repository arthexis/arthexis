"""Local systemd/UID/cgroup observations for a durable writer-start fence."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


class WriterObservationError(RuntimeError):
    def __init__(self, code: str, *, retryable: bool = False):
        self.retryable = retryable
        super().__init__(code)


@dataclass(frozen=True)
class WriterObservation:
    """Physical writer identities must come from reviewed local product configuration."""

    units: tuple[str, ...]
    cgroups: tuple[str, ...]
    database: Path
    uid: int | None
    processes: Path = Path("/proc")
    cgroup_root: Path = Path("/sys/fs/cgroup")

    def check(self) -> None:
        if not self.units or not self.cgroups:
            raise WriterObservationError("writer_inventory_missing")
        if self.uid is not None and self.uid <= 0:
            raise WriterObservationError("writer_uid_invalid")
        try:
            active = subprocess.check_output(
                [
                    "/usr/bin/systemctl",
                    "list-units",
                    "--no-legend",
                    "--plain",
                    "--no-pager",
                    "--state=active,activating,deactivating,reloading",
                    "--",
                    *self.units,
                ],
                text=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            raise WriterObservationError("writer_observation_unavailable") from None
        if active.strip():
            raise WriterObservationError("writer_units_active", retryable=True)
        if self.uid is not None:
            try:
                if not self.processes.is_dir():
                    raise WriterObservationError("writer_observation_unavailable")
                for process in self.processes.iterdir():
                    if not process.name.isascii() or not process.name.isdigit():
                        continue
                    try:
                        if process.stat().st_uid == self.uid:
                            raise WriterObservationError(
                                "service_account_process_present", retryable=True
                            )
                    except FileNotFoundError:
                        continue
            except OSError:
                raise WriterObservationError("writer_observation_unavailable") from None
        if not (self.cgroup_root / "cgroup.controllers").is_file():
            raise WriterObservationError("cgroup_v2_unavailable")
        for pattern in self.cgroups:
            try:
                for group in self.cgroup_root.glob(pattern):
                    try:
                        events = dict(
                            line.split()
                            for line in (group / "cgroup.events").read_text().splitlines()
                        )
                    except FileNotFoundError:
                        raise WriterObservationError(
                            "writer_observation_changed", retryable=True
                        ) from None
                    if events.get("populated") not in ("0", "1"):
                        raise WriterObservationError("writer_observation_unavailable")
                    if events["populated"] == "1":
                        raise WriterObservationError("writer_cgroup_populated", retryable=True)
            except (OSError, ValueError):
                raise WriterObservationError("writer_observation_unavailable") from None
        if any(
            os.path.lexists(str(self.database) + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        ):
            raise WriterObservationError("store_sidecar_present", retryable=True)

    def wait(self, timeout: float = 30) -> None:
        """Retry natural teardown only; never stop/kill a process or bypass the gate."""
        if timeout < 0:
            raise ValueError("timeout must be nonnegative")
        deadline = time.monotonic() + timeout
        while True:
            try:
                self.check()
                return
            except WriterObservationError as error:
                remaining = deadline - time.monotonic()
                if not error.retryable or remaining <= 0:
                    raise
                time.sleep(min(1, remaining))
