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

# The parser/linter and bundled fallback remain exactly pinned. An already
# installed Ansible runtime is separately qualified by its native version and
# executable imports; distribution-maintained dependency versions need not
# match the development wheel lock.
SUPPORTED_PYTHON = ((3, 12), (3, 13))
MINIMUM_RUNTIME_CORE = "2.16"
CHECK = (
    f"SUPPORTED_PYTHON = {SUPPORTED_PYTHON!r}\n"
    f"MINIMUM_RUNTIME_CORE = {MINIMUM_RUNTIME_CORE!r}\n"
    + r"""
import importlib.metadata as metadata
import sys
if sys.version_info[:2] not in SUPPORTED_PYTHON:
    raise SystemExit(11)
try:
    core = metadata.version("ansible-core")
except metadata.PackageNotFoundError:
    raise SystemExit(10) from None
try:
    from packaging.version import Version
    version = Version(core)
except (ImportError, ValueError):
    raise SystemExit(13) from None
if version < Version(MINIMUM_RUNTIME_CORE) or version.is_prerelease or version.is_devrelease:
    raise SystemExit(12)
try:
    import ansible.cli.playbook
    import ansible.cli.galaxy
except (ImportError, OSError):
    raise SystemExit(13) from None
"""
)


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
    for name in ("python3", *(f"python{major}.{minor}" for major, minor in SUPPORTED_PYTHON)):
        if found := shutil.which(name):
            result.append(Path(found))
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
            r"^ansible-core==([0-9]+\.[0-9]+\.[0-9]+)(?: --hash=sha256:[a-f0-9]{64})+$",
            lock.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
    except (OSError, UnicodeError):
        matches = []
    versions = "/".join(f"{major}.{minor}" for major, minor in SUPPORTED_PYTHON)
    if len(matches) == 1:
        return (
            f"Python {versions}, ansible-core >= {MINIMUM_RUNTIME_CORE}; "
            f"offline fallback pins ansible-core {matches[0]}"
        )
    return f"Python {versions}, ansible-core >= {MINIMUM_RUNTIME_CORE}; offline fallback uses the bundle lock"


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


def bootstrap(wheelhouse: Path) -> Path | None:
    """Find a supported interpreter for an isolated offline wheel install."""
    # The wheelhouse is profile-specific. Derive its CPython ABI coverage from
    # filenames, not a second version pin. pip still verifies every wheel/hash.
    exact: dict[str, set[tuple[int, int]]] = {}
    for path in wheelhouse.glob("*.whl"):
        parts = path.name[:-4].split("-")
        if len(parts) < 5:
            continue
        tags = parts[-3].split(".")
        versions = {
            (int(tag[2]), int(tag[3:]))
            for tag in tags
            if re.fullmatch(r"cp[0-9]{2,3}", tag) and parts[-2] == tag
        }
        if versions:
            exact.setdefault(parts[0], set()).update(versions)
    supported = tuple(
        version
        for version in SUPPORTED_PYTHON
        if all(version in group for group in exact.values())
    )
    check = f"import sys; assert sys.version_info[:2] in {supported!r}; import venv, ensurepip"
    for candidate in candidates():
        if not candidate.is_absolute() or not candidate.is_file():
            continue
        try:
            result = subprocess.run(
                [str(candidate), "-I", "-B", "-c", check],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            if result.returncode == 0:
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "--bootstrap":
        selected = bootstrap(Path(sys.argv[2]))
        if selected is None:
            return 1
        print(selected)
        return 0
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
