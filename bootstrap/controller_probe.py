"""Select an already installed compatible local Ansible controller, or refuse.

The caller supplies the trusted bundle's existing lock and private controller
configuration. No install, upgrade, host mutation or network operation occurs.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Run under the candidate interpreter in isolated mode. Check only the core's
# active dependency closure, not unrelated linter/build dependencies; every
# active requirement must match the lock and its dependency constraint.
CHECK = r"""
import importlib.metadata as metadata
import re
import sys
from pathlib import Path
if sys.version_info[:2] != (3, 12):
    raise SystemExit(11)
try:
    core = metadata.version("ansible-core")
except metadata.PackageNotFoundError:
    raise SystemExit(10) from None
try:
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    from packaging.version import Version
except ImportError:
    raise SystemExit(13) from None
pins = {}
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    match = re.fullmatch(r"([A-Za-z0-9_.-]+)==([^\s]+) --hash=sha256:[a-f0-9]{64}", line)
    if match is None:
        raise SystemExit(1)
    key = canonicalize_name(match[1])
    if key in pins:
        raise SystemExit(1)
    pins[key] = Version(match[2])
if "ansible-core" not in pins:
    raise SystemExit(14)
if Version(core) != pins["ansible-core"]:
    raise SystemExit(12)
pending = [Requirement("ansible-core")]
seen = set()
while pending:
    req = pending.pop()
    if req.marker is not None and not req.marker.evaluate({"extra": ""}):
        continue
    if req.extras or req.url:
        raise SystemExit(1)
    key = canonicalize_name(req.name)
    try:
        version = Version(metadata.version(req.name))
    except metadata.PackageNotFoundError:
        raise SystemExit(13) from None
    if key not in pins or version != pins[key] or not req.specifier.contains(version, prereleases=True):
        raise SystemExit(13)
    if key not in seen:
        seen.add(key)
        pending.extend(Requirement(value) for value in metadata.requires(req.name) or ())
import ansible.cli.playbook
import ansible.cli.galaxy
"""


def candidates() -> list[Path]:
    result = []
    configured = os.environ.get("ANSIBLER_CONTROLLER_PYTHON")
    if configured:
        result.append(Path(configured))
    result.append(Path(sys.executable))
    cli = shutil.which("ansible-playbook")
    if cli:
        try:
            with Path(cli).open("rb") as stream:
                line = stream.readline(512).decode("utf-8")
            # Never run the launcher or interpret a shell wrapper/shebang args.
            match = re.fullmatch(r"#!(/[^\s]+/python(?:3(?:\.[0-9]{1,2})?)?)\n", line)
            if match:
                result.append(Path(match[1]))
        except (OSError, UnicodeError):
            pass
    return list(dict.fromkeys(result))


# Only these fixed descriptions can leave the probe; no candidate path,
# package metadata, exception text, or command output is logged.
DIAGNOSTICS = {
    10: "Ansible core missing",
    11: "Python version unsupported",
    12: "Ansible core version incompatible",
    13: "Ansible dependencies incompatible",
    14: "controller probe failed",
}


def expected_profile(lock: Path) -> str:
    try:
        matches = re.findall(
            r"^ansible-core==([0-9]+\.[0-9]+\.[0-9]+) --hash=sha256:[a-f0-9]{64}$",
            lock.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
    except (OSError, UnicodeError):
        matches = []
    if len(matches) == 1:
        return f"Python 3.12, ansible-core {matches[0]} and locked active dependencies"
    return "Python 3.12 and the bundle's exact controller lock"


def probe(lock: Path) -> tuple[Path | None, tuple[int, ...]]:
    reasons: set[int] = set()
    for candidate in candidates():
        try:
            if not candidate.is_absolute() or not candidate.is_file():
                reasons.add(10)
                continue
            result = subprocess.run(
                [str(candidate), "-I", "-B", "-c", CHECK, str(lock)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            if result.returncode == 0:
                return candidate, ()
            reasons.add(result.returncode if result.returncode in DIAGNOSTICS else 14)
        except (OSError, subprocess.TimeoutExpired):
            reasons.add(14)
    return None, tuple(sorted(reasons or {10}))


def main() -> int:
    if len(sys.argv) != 2:
        return 2
    lock = Path(sys.argv[1]).absolute()
    chosen, reasons = probe(lock)
    if chosen is None:
        detail = "; ".join(DIAGNOSTICS[reason] for reason in reasons)
        print(f"{detail}. Required: {expected_profile(lock)}.")
        return 1
    print(chosen)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
