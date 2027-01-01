#!/usr/bin/python3
"""Transaction boundary for explicit Arthexis deployment, never eligibility staging."""
from contextlib import closing
import hashlib
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path("/opt/arthexis")
DATA = Path("/var/lib/arthexis")
BACKUPS = Path("/var/lib/arthexis-backups")
SERVICE = "arthexis.service"
DB = DATA / "db.sqlite3"
PROC_ROOT = Path("/proc")
CGROUP_ROOT = Path("/sys/fs/cgroup")


# The admitted source bundle vendors the exact reviewed Ansibler helpers.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from bootstrap import activation as lifecycle_api, sqlite_reservation as reservation_api
from bootstrap import writer_observation as observation_api


class CutoverBlocked(RuntimeError):
    """Fixed, non-secret reason for a failed cutover prerequisite."""

    def __init__(self, code, *, retryable=False):
        self.code = code
        self.retryable = retryable
        super().__init__("arthexis-cutover:" + code)


def run(*args):
    subprocess.run(args, check=True, timeout=600)


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def point(target):
    pointer = ROOT / "current"
    if target is None:
        pointer.unlink(missing_ok=True)
    else:
        pending = ROOT / ".current-next"
        if os.path.lexists(pending):
            raise RuntimeError("unreconciled release pointer")
        pending.symlink_to(target)
        os.replace(pending, pointer)
    sync_dir(ROOT)


def ready(expected):
    for _ in range(20):
        try:
            subprocess.run(["systemctl", "is-active", "--quiet", SERVICE], check=True, timeout=5)
            pid = int(subprocess.check_output(["systemctl", "show", SERVICE, "-p", "MainPID", "--value"], text=True, timeout=5))
            if pid <= 0 or Path("/proc", str(pid), "cwd").resolve(strict=True) != Path(expected).resolve(strict=True):
                raise RuntimeError("wrong active Arthexis release")
            listeners = subprocess.check_output(["ss", "-H", "-lntp", "( sport = :8888 )"], text=True, timeout=5).splitlines()
            if (len(listeners) != 1 or "127.0.0.1:8888" not in listeners[0].split()
                    or not re.search(r"pid=" + str(pid) + r",", listeners[0])):
                raise RuntimeError("loopback listener does not belong to active Arthexis process")
            request = Request("http://127.0.0.1:8888/health/", headers={"Host": "arthexis.com"})
            with urlopen(request, timeout=2) as response:
                if response.status == 200 and json.load(response) == {"status": "ok"}:
                    return
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            pass
        time.sleep(1)
    raise RuntimeError("Arthexis loopback health not verified")


def checked_db(path):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("unsafe SQLite file")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("SQLite integrity check failed")


def backup(source, destination):
    checked_db(source)
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as old:
        with closing(sqlite3.connect(destination)) as new:
            old.backup(new)
            new.commit()
    os.chmod(destination, 0o600)
    checked_db(destination)
    with destination.open("rb") as stream:
        os.fsync(stream.fileno())
    sync_dir(destination.parent)


def run_as_arthexis(source, command, *, data_dir=DATA):
    run("/usr/bin/systemd-run", "--quiet", "--wait", "--pipe", "--collect",
        "--unit=arthexis-schema-maintenance", "--slice=arthexis.slice",
        "-p", "User=arthexis", "-p", "Group=arthexis",
        "-p", "RuntimeMaxSec=540", "-p", "TimeoutStopSec=15",
        "-p", "KillMode=control-group", "-p", "BindsTo=arthexis-deployment.service",
        "-p", "UMask=0077",
        "-p", "EnvironmentFile=/etc/arthexis/runtime.env",
        "-p", "EnvironmentFile=-/etc/arthexis/site.env",
        "-p", "EnvironmentFile=-/etc/arthexis/mail.env",
        "-p", "WorkingDirectory=" + str(source),
        "--setenv=ARTHEXIS_DATA_DIR=" + str(data_dir),
        "--setenv=ARTHEXIS_DATABASE_PATH=" + str(data_dir / "db.sqlite3"),
        "--setenv=ARTHEXIS_ALLOWED_HOSTS=arthexis.com,www.arthexis.com,127.0.0.1,localhost",
        "--setenv=PYTHONDONTWRITEBYTECODE=1",
        str(source / ".venv/bin/python"), *command)


def migrate(source, command, *, data_dir=DATA):
    run_as_arthexis(source, [str(source / "manage.py"), *command], data_dir=data_dir)


def restore(snapshot, failed):
    # Called only after confirmed service stop. Preserve unsuccessful DB
    # and sidecars as evidence rather than silently deleting them.
    for path in (DB, Path(str(DB) + "-wal"), Path(str(DB) + "-shm"), Path(str(DB) + "-journal")):
        if os.path.lexists(path):
            if path.is_symlink() or not path.is_file():
                raise RuntimeError("unsafe database recovery file")
            shutil.move(path, failed / path.name)
    if snapshot:
        checked_db(snapshot)
        shutil.copyfile(snapshot, DB)
        shutil.chown(DB, user="arthexis", group="arthexis")
        os.chmod(DB, 0o600)
        checked_db(DB)
    sync_dir(DATA)


def schedule_mail(target):
    """Start a timer only; do not contact the mail relay or wait for mail."""
    if not (Path(target) / "apps/base/management/commands/mail_drain.py").is_file():
        return
    try:
        run("systemctl", "enable", "arthexis-mail.timer")
        run("systemctl", "start", "--no-block", "arthexis-mail.timer")
    except (subprocess.SubprocessError, OSError):
        print("Mail timer unavailable; application activation unaffected.")


def collect_assets(source, output):
    shutil.chown(output, user="arthexis", group="arthexis")
    run("/usr/bin/systemd-run", "--quiet", "--wait", "--pipe", "--collect",
        "-p", "User=arthexis", "-p", "PrivateNetwork=yes", "-p", "PrivateTmp=yes",
        "-p", "ProtectSystem=strict", "-p", "ProtectHome=yes", "-p", "NoNewPrivileges=yes",
        "-p", "InaccessiblePaths=/var/lib/arthexis /etc/arthexis",
        "-p", "ReadWritePaths=" + str(output), "-p", "WorkingDirectory=" + str(source),
        "-p", "RuntimeMaxSec=120", "--setenv=ARTHEXIS_DATABASE_PATH=:memory:",
        "--setenv=ARTHEXIS_STATIC_ROOT=" + str(output), "--setenv=PYTHONDONTWRITEBYTECODE=1",
        str(source / ".venv/bin/python"), "manage.py", "collectstatic", "--noinput", "-v", "0")


def prepare_assets(source):
    """Publish only a complete static tree, before moving the existing release pointer."""
    public = source / ".public-static"
    if os.path.lexists(public):
        if (public.is_symlink() or not (public / "admin/css/base.css").is_file()
                or (source.parent / ".static-ready").read_text().strip() != source.parent.name):
            raise RuntimeError("unmanaged static tree")
        return
    with tempfile.TemporaryDirectory(dir=source.parent) as directory:
        stage = Path(directory)
        collect_assets(source, stage)
        for path in [stage, *stage.rglob("*")]:
            if path.is_symlink() or not (path.is_dir() or (
                    path.is_file() and path.stat().st_nlink == 1)):
                raise RuntimeError("invalid static artifact")
        if not (stage / "admin/css/base.css").is_file():
            raise RuntimeError("incomplete static tree")
        for path in [stage, *stage.rglob("*")]:
            os.chown(path, os.geteuid(), os.getegid(), follow_symlinks=False)
            path.chmod(0o755 if path.is_dir() else 0o644)
        (source.parent / ".static-ready").write_text(source.parent.name + "\n")
        stage.rename(public)


def presentation_release(target):
    version = target / "VERSION"
    if not version.exists():
        return False
    return version.read_text().strip().startswith("4.")


def generation(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT generation FROM base_schemageneration").fetchall()
    if rows not in ([(2,)], [(4,)]):
        raise RuntimeError("unrecognized store generation")
    return rows[0][0]


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require_stopped_writers(*, providers_only=False):
    managed = [] if providers_only else [
        SERVICE, "arthexis-mail.timer", "arthexis-mail.service",
        "arthexis-store-preparation.service", "arthexis-schema-maintenance.service",
    ]
    # Independent observations are still required by the native lifecycle.
    units = subprocess.check_output([
        "systemctl", "list-units", "--no-legend", "--plain", "--no-pager",
        "--state=active,activating,deactivating,reloading", *managed,
        "arthexis-drive.socket", "arthexis-drive@*.service",
        "arthexis-publications.socket", "arthexis-publications@*.service",
    ], text=True, timeout=10)
    if units.strip():
        raise CutoverBlocked("writer_units_active", retryable=True)

    if not providers_only:
        # A stopped unit does not prove an escaped worker has released the DB.
        import pwd
        uid = pwd.getpwnam("arthexis").pw_uid
        for proc in PROC_ROOT.glob("[0-9]*"):
            try:
                if proc.stat().st_uid == uid:
                    raise CutoverBlocked("service_account_process_present", retryable=True)
            except FileNotFoundError:
                # The process exited before stat. It cannot still hold the DB.
                continue

    # Provider-only fencing still needs independent provider cgroup evidence.
    if not (CGROUP_ROOT / "cgroup.controllers").is_file():
        raise CutoverBlocked("cgroup_v2_unavailable")
    patterns = ["**/arthexis-drive@*.service", "**/arthexis-publications@*.service"]
    if not providers_only:
        patterns.extend([
            "arthexis.slice/arthexis.service", "arthexis.slice/arthexis-mail.service",
            "arthexis.slice/arthexis-store-preparation.service",
            "arthexis.slice/arthexis-schema-maintenance.service",
        ])
    for pattern in patterns:
        for group in CGROUP_ROOT.glob(pattern):
            try:
                events = dict(line.split() for line in (group / "cgroup.events").read_text().splitlines())
            except FileNotFoundError:
                # A dynamic unit may disappear during inspection. Re-observe
                # the complete fence rather than treating this as proof.
                raise CutoverBlocked("writer_observation_changed", retryable=True) from None
            except (OSError, ValueError):
                raise CutoverBlocked("writer_observation_unavailable") from None
            if events.get("populated") not in ("0", "1"):
                raise CutoverBlocked("writer_observation_unavailable")
            if events["populated"] == "1":
                raise CutoverBlocked("writer_cgroup_populated", retryable=True)

    if any(os.path.lexists(str(DB) + suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise CutoverBlocked("store_sidecar_present", retryable=True)


def wait_stopped_writers(*, providers_only=False, timeout=30):
    """Allow ordinary teardown to settle, without weakening any fence."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            require_stopped_writers(providers_only=providers_only)
            return
        except CutoverBlocked as error:
            remaining = deadline - time.monotonic()
            if not error.retryable or remaining <= 0:
                raise
            time.sleep(min(1, remaining))


def run_preparation(target, image, custody, digest):
    # Root-owned parent stays inaccessible to web/mail and to the relay.
    # Expose just the input and private output in a transient mount namespace.
    try:
        result = subprocess.run([
            "/usr/bin/systemd-run", "--quiet", "--wait", "--service-type=exec",
            "--unit=arthexis-store-preparation", "--slice=arthexis.slice",
            "-p", "User=arthexis", "-p", "Group=arthexis", "-p", "UMask=0077",
            "-p", "StandardOutput=null", "-p", "StandardError=null",
            "-p", "BindsTo=arthexis-deployment.service", "-p", "KillMode=control-group",
            "-p", "RuntimeMaxSec=540", "-p", "PrivateNetwork=yes", "-p", "PrivateTmp=yes",
            "-p", "NoNewPrivileges=yes", "-p", "ProtectSystem=strict", "-p", "ProtectHome=yes",
            "-p", "InaccessiblePaths=/etc/arthexis /var/lib/arthexis",
            "-p", "TemporaryFileSystem=/run",
            "-p", f"BindReadOnlyPaths={image}:/run/before.sqlite",
            "-p", f"BindPaths={custody}:/run/custody",
            "-p", "ReadWritePaths=/run/custody",
            "-p", "WorkingDirectory=" + str(target),
            "--setenv=PATH=" + str(target / ".venv/bin") + ":/usr/bin:/bin",
            "/bin/sh", str(target / "deploy.sh"), "prepare-store",
            "/run/before.sqlite", digest, "/run/custody",
        ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=570)
    except (OSError, subprocess.SubprocessError):
        raise CutoverBlocked("preparation_process_unavailable") from None
    if result.returncode:
        raise CutoverBlocked("preparation_process_failed")


def transition_attempt(target, old):
    """Select new custody only after verifying every retained rollback.

    A new reviewed revision takes a fresh snapshot. Previous attempts remain
    immutable; no same-revision replay, interrupted activation, or ambiguous
    predecessor is accepted. This is a recovery check, not a second permission.
    """
    original = BACKUPS / "transition-v4"
    retries = sorted(BACKUPS.glob("transition-v4-retry-*"))
    if not os.path.lexists(original):
        if retries:
            raise RuntimeError("unreconciled transition custody")
        return original
    if os.path.lexists(ROOT / ".activation-pending") or os.path.lexists(ROOT / ".writer-fence"):
        raise RuntimeError("prior activation requires review")
    import pwd
    root_uid = os.geteuid()
    app_uid = pwd.getpwnam("arthexis").pw_uid

    def private_directory(path, uid):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or stat.S_IMODE(info.st_mode) != 0o700:
            raise RuntimeError("untrusted transition custody")

    def private_file(path, uid, mode, limit=None):
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != uid
                or stat.S_IMODE(info.st_mode) != mode or not info.st_size
                or (limit is not None and info.st_size > limit)):
            raise RuntimeError("untrusted transition evidence")
        return path

    private_directory(BACKUPS, root_uid)
    private_directory(original, root_uid)
    diagnostic = json.loads(private_file(ROOT / ".activation-diagnostic.json", root_uid, 0o600, 4096).read_bytes())
    failed = diagnostic.get("revision")
    revision = target.parent.name
    if (set(diagnostic) != {"schema", "revision", "reason"} or diagnostic["schema"] != 1
            or not isinstance(failed, str) or not re.fullmatch(r"[a-f0-9]{40}", failed)
            or not re.fullmatch(r"[a-f0-9]{40}", revision) or failed == revision
            or diagnostic["reason"] not in ("activation_failed", "before_image_drift",
                                            "writer_reservation_unavailable", "foreign_store_handle",
                                            "service_account_process_present")):
        raise RuntimeError("prior transition requires review")
    if old is None or (ROOT / "current").resolve(strict=True) != old:
        raise RuntimeError("prior release identity changed")
    contract = json.loads((target / "transition/v4/contract.json").read_bytes())
    if old.parent.name != contract["revision"]:
        raise RuntimeError("legacy source revision changed")

    def rollback_record(prior):
        records = list(BACKUPS.glob(prior + "-*"))
        if len(records) != 1:
            raise RuntimeError("prior rollback evidence ambiguous")
        record = records[0]
        private_directory(record, root_uid)
        if os.path.lexists(record / "activated.json"):
            raise RuntimeError("prior release may have opened writers")
        receipt = private_file(record / "rolled-back.json", root_uid, 0o600, 8192)
        checkpoint, backup_record = map(json.loads, receipt.read_text().splitlines())
        snapshot = private_file(record / "before.sqlite3", root_uid, 0o600)
        if (checkpoint != {"previous": str(old), "target": str(ROOT / "releases" / prior / "source")}
                or backup_record != {"backup": str(snapshot), "evidence": str(record)}):
            raise RuntimeError("prior rollback receipt mismatch")
        return snapshot, receipt

    known = set()
    timestamps = {}
    for attempt in retries:
        private_directory(attempt, root_uid)
        prior = attempt.name.removeprefix("transition-v4-retry-")
        if not re.fullmatch(r"[a-f0-9]{40}", prior) or prior == revision:
            raise RuntimeError("invalid or repeated transition revision")
        snapshot, receipt = rollback_record(prior)
        image = private_file(attempt / "before.sqlite", app_uid, 0o400)
        if fingerprint(snapshot) != fingerprint(image) or generation(snapshot) != 2:
            raise RuntimeError("prior before-image mismatch")
        known.add(prior)
        timestamps[prior] = receipt.stat().st_mtime_ns

    # The original pre-reservation revision predates explicit attempt names.
    # Resolve it uniquely using its owner-private matching rollback checkpoint
    # and snapshot. Do not import, alter or export any prior evidence.
    original_image = private_file(original / "before.sqlite", app_uid, 0o400)
    original_digest = fingerprint(original_image)
    candidates = []
    if not retries:
        candidates.append(failed)
    else:
        for record in BACKUPS.iterdir():
            match = re.fullmatch(r"([a-f0-9]{40})-[A-Za-z0-9_-]+", record.name)
            if match and match[1] not in known and (record / "rolled-back.json").is_file():
                candidates.append(match[1])
    matches = []
    for prior in sorted(set(candidates)):
        try:
            snapshot, receipt = rollback_record(prior)
        except (OSError, ValueError, RuntimeError):
            continue
        if fingerprint(snapshot) == original_digest and generation(snapshot) == 2:
            matches.append((prior, receipt.stat().st_mtime_ns))
    if len(matches) != 1 or matches[0][0] == revision:
        raise RuntimeError("original rollback evidence ambiguous")
    known.add(matches[0][0])
    timestamps[matches[0][0]] = matches[0][1]
    if failed not in known or timestamps[failed] != max(timestamps.values()):
        raise RuntimeError("latest rollback diagnostic does not match retained custody")
    return BACKUPS / ("transition-v4-retry-" + revision)


def prepare_presentation(target, snapshot, *, attempt=None):
    """A 4.x release with a generation 2 before-image is the sole import edge."""
    if snapshot is None or generation(snapshot) == 4:
        return None
    wait_stopped_writers()
    attempt = attempt or BACKUPS / "transition-v4"
    attempt.mkdir(mode=0o700, exist_ok=False)
    sync_dir(BACKUPS)
    image = attempt / "before.sqlite"
    custody = attempt / "custody"
    custody.mkdir(mode=0o700)
    shutil.copyfile(snapshot, image)
    image.chmod(0o400)
    with image.open("rb") as stream:
        os.fsync(stream.fileno())
    digest = fingerprint(snapshot)
    if fingerprint(image) != digest:
        raise RuntimeError("before-image mismatch")
    for item in (image, custody):
        shutil.chown(item, user="arthexis", group="arthexis")
    sync_dir(attempt)
    run_preparation(target, image, custody, digest)
    work = custody / "pre-4.0"
    verified = work / "verified"
    receipt = work / "prepared.json"
    try:
        if any(p.is_symlink() or not p.is_dir() for p in (custody, work, verified)):
            raise RuntimeError("unsafe preparation directory")
        files = ("candidate.sqlite", "manifest.json", "archive.sqlite", "private-report.json")
        for path in (receipt, *(verified / name for name in files)):
            if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
                raise RuntimeError("unsafe preparation evidence")
        result = json.loads(receipt.read_text())
        if (fingerprint(snapshot) != digest or result["before"] != digest
                or result["verified"] != {name: fingerprint(verified / name) for name in files}):
            raise RuntimeError("preparation evidence mismatch")
        manifest = json.loads((verified / "manifest.json").read_text())
        if (manifest["snapshot_sha256"] != result["verified"]["archive.sqlite"]
                or manifest["integrity"] != "ok" or manifest["foreign_key_errors"] != 0):
            raise RuntimeError("invalid archive inventory")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        raise CutoverBlocked("preparation_evidence_invalid") from None
    candidate = verified / "candidate.sqlite"
    try:
        checked_db(candidate)
        if generation(candidate) != 4:
            raise RuntimeError("invalid prepared generation")
    except (OSError, sqlite3.Error, RuntimeError):
        raise CutoverBlocked("candidate_validation_failed") from None
    # systemd-run --wait proves the command completed, not that its cgroup
    # and every service-account process have disappeared. The exclusive
    # reservation and durable start gate remain held while teardown settles.
    wait_stopped_writers()
    return candidate


def install_candidate(candidate, reservation, *, expected_digest=None):
    """Stage privately; the held SQLite reservation owns final promotion."""
    with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as stage:
        with candidate.open("rb") as source:
            shutil.copyfileobj(source, stage)
        stage.flush()
        os.fsync(stage.fileno())
    staged = Path(stage.name)
    checksum = fingerprint(candidate)
    if (expected_digest is not None and checksum != expected_digest) or fingerprint(staged) != checksum:
        raise RuntimeError("candidate copy mismatch")
    shutil.chown(staged, user="arthexis", group="arthexis")
    wait_stopped_writers()
    # The reservation independently rechecks exact store identity and open
    # handles immediately before replacement, without releasing the lock.
    reservation.promote(staged, checksum)
    return checksum


def seal_writer_gate(revision):
    gate = ROOT / ".writer-fence"
    fd = os.open(gate, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(revision + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(ROOT)


def release_writer_gate(revision):
    gate = ROOT / ".writer-fence"
    info = gate.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1 or info.st_size != 41 or gate.read_text() != revision + "\n"):
        raise RuntimeError("writer gate identity changed")
    gate.unlink()
    sync_dir(ROOT)


def candidate_migration(source, operation, work, *, fresh=False):
    command = [
        str(source / "bootstrap/candidate_migration.py"), operation,
        "--resource", "arthexis_store", "--project", str(source),
        "--settings", "arthexis.settings", "--database", str(work / DB.name),
    ]
    if fresh:
        command.append("--fresh")
    run_as_arthexis(source, command, data_dir=work)


def retain_candidate_receipts(work, evidence, candidate, uid, snapshot):
    documents = {}
    for name in ("migration-plan.json", "migration-applied.json", "migration-verified.json"):
        path = work / name
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                    or not os.path.samestat(info, path.lstat())):
                raise CutoverBlocked("candidate_validation_failed")
            data = stream.read()
        documents[name] = json.loads(data)
        lifecycle_api.exclusive_record(evidence / name, data)
    plan = documents["migration-plan.json"]
    applied = documents["migration-applied.json"]
    verified = documents["migration-verified.json"]
    if (type(plan["pending"]) is not int or plan["pending"] < 0
            or plan["state"] not in ("pending", "ready")
            or applied["state"] not in ("migrated", "ready") or verified["state"] != "ready"
            or any(re.fullmatch(r"[a-f0-9]{64}", report[key]) is None
                   for report in (plan, applied, verified) for key in ("plan_sha256", "database_sha256"))
            or (snapshot is not None and plan["database_sha256"] != fingerprint(snapshot))
            or applied["pending"] != 0 or verified["pending"] != 0
            or applied["plan_sha256"] != verified["plan_sha256"]
            or verified["database_sha256"] != fingerprint(candidate)):
        raise CutoverBlocked("candidate_validation_failed")
    return verified["database_sha256"]


def activate_current(revision, target, old, *, controller=None):
    """Ordinary 4.x activation through the pinned Ansibler lifecycle."""
    import pwd

    uid = pwd.getpwnam("arthexis").pw_uid
    evidence = Path(tempfile.mkdtemp(prefix=revision + "-", dir=BACKUPS))
    snapshot = evidence / "before.sqlite3" if old else None
    attempt = lifecycle_api.Activation(ROOT, evidence, revision, target, controller=controller)
    writer = observation_api.WriterObservation(
        units=(SERVICE, "arthexis-mail.timer", "arthexis-mail.service",
               "arthexis-store-preparation.service", "arthexis-schema-maintenance.service",
               DRIVE, "arthexis-drive@*.service", PUBLIC, "arthexis-publications@*.service"),
        cgroups=("**/arthexis-drive@*.service", "**/arthexis-publications@*.service",
                 "arthexis.slice/arthexis.service", "arthexis.slice/arthexis-mail.service",
                 "arthexis.slice/arthexis-store-preparation.service",
                 "arthexis.slice/arthexis-schema-maintenance.service"),
        database=DB, uid=uid, processes=PROC_ROOT, cgroup_root=CGROUP_ROOT,
    )
    reservation = None
    work = None
    candidate = None
    candidate_digest = None
    promoted = False

    def close_reservation():
        nonlocal reservation
        if reservation is not None:
            reservation.__exit__(None, None, None)
            reservation = None

    def stop():
        # Also reached on an exception between preparation and promotion.
        # Never retain an exclusive database lock when restarting the old web.
        close_reservation()
        run("systemctl", "daemon-reload")
        run("systemctl", "stop", "arthexis-mail.timer", "arthexis-mail.service")
        run("systemctl", "stop", SERVICE)

    def observe():
        try:
            writer.wait()
        except observation_api.WriterObservationError as error:
            raise CutoverBlocked(str(error), retryable=error.retryable) from None

    def verify_store(path):
        checked_db(path)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise CutoverBlocked("candidate_validation_failed")
        if generation(path) != 4:
            raise CutoverBlocked("candidate_validation_failed")

    def prepare(transaction):
        nonlocal reservation, work, candidate, candidate_digest
        try:
            if snapshot:
                inspect_store()
                reservation = reservation_api.SQLiteReservation(DB, uid)
                reservation.__enter__()
                reservation.snapshot(snapshot)
                checked_db(snapshot)
            transaction.record_backup(snapshot)
            work = Path(tempfile.mkdtemp(prefix=".ordinary-candidate-", dir=DATA))
            shutil.chown(work, user="arthexis", group="arthexis")
            candidate = work / DB.name
            if snapshot:
                shutil.copyfile(snapshot, candidate)
                candidate.chmod(0o600)
                shutil.chown(candidate, user="arthexis", group="arthexis")
            # Native Django graph and seed execute as the service account
            # against the isolated candidate, never the reserved live store.
            candidate_migration(target, "plan", work, fresh=snapshot is None)
            candidate_migration(target, "apply", work)
            migrate(target, ["seed"], data_dir=work)
            candidate_migration(target, "verify", work)
            observe()
            reservation_api.standalone(candidate, uid)
            verify_store(candidate)
            candidate_digest = retain_candidate_receipts(work, evidence, candidate, uid, snapshot)
        except BaseException:
            close_reservation()
            raise

    def promote():
        nonlocal promoted
        try:
            if reservation is not None:
                try:
                    install_candidate(candidate, reservation, expected_digest=candidate_digest)
                finally:
                    promoted = reservation.replaced
            else:
                if os.path.lexists(DB) or fingerprint(candidate) != candidate_digest:
                    raise CutoverBlocked("store_identity")
                # Fresh install, not an overwrite of an unrecognized store.
                os.link(candidate, DB, follow_symlinks=False)
                promoted = True
                candidate.unlink()
                sync_dir(DATA)
        finally:
            close_reservation()

    def verify():
        verify_store(DB)
        if fingerprint(DB) != candidate_digest:
            raise CutoverBlocked("candidate_install_failed")

    def start_and_verify():
        run("systemctl", "start", SERVICE)
        ready(target)
        run("systemctl", "enable", SERVICE)

    def restore_previous():
        if promoted:
            restore(snapshot, evidence)

    def restart_previous():
        if old:
            run("systemctl", "start", SERVICE)
            ready(old)
        else:
            run("systemctl", "disable", SERVICE)

    try:
        lifecycle_api.activate(
            attempt, stop=stop, observe_stopped=observe, prepare=prepare,
            promote=promote, verify_candidate=verify,
            start_and_verify=start_and_verify, restore_before_reopen=restore_previous,
            restart_previous=restart_previous,
        )
    finally:
        close_reservation()
    # Candidate work is no longer needed after confirmed activation. Failed
    # and interrupted attempts preserve their private working files.
    if work is not None:
        shutil.rmtree(work)
    print("activated")


def activate(revision, *, transition=None, controller=None):
    target = ROOT / "releases" / revision / "source"
    if (target.parent / ".complete").read_text().strip() != revision:
        raise RuntimeError("incomplete release")
    pointer = ROOT / "current"
    old = os.readlink(pointer) if pointer.is_symlink() else None
    presentation = presentation_release(target)
    if presentation and old != str(target):
        # Refuse an unfenced provider before touching assets, journal or services.
        require_stopped_writers(providers_only=True)
    if (ROOT / ".managed-ingress").is_file():
        prepare_assets(target)
    if old == str(target):
        run("systemctl", "daemon-reload")
        run("systemctl", "start", SERVICE)
        ready(target)
        run("systemctl", "enable", SERVICE)
        schedule_mail(target)
        print("verified")
        return
    if old is None and DB.exists():
        raise RuntimeError("unmanaged database")
    if old is None and subprocess.check_output(["ss", "-H", "-lnt", "( sport = :8888 )"], text=True, timeout=5).strip():
        raise RuntimeError("Arthexis loopback port already occupied")
    if old and not DB.is_file():
        raise RuntimeError("missing existing database")
    # The reviewed one-time legacy conversion remains unchanged; ordinary
    # generation-4 upgrades use the shared local activation boundary.
    if presentation and (old is None or generation(DB) == 4):
        if transition is not None:
            raise CutoverBlocked("before_image_drift")
        activate_current(revision, target, old, controller=controller)
        return
    # A root-only durable pending marker prevents blind retry after interruption.
    journal = ROOT / ".activation-pending"
    fd = os.open(journal, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"previous": old, "target": str(target)}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(ROOT)
    seal_writer_gate(revision)
    run("systemctl", "daemon-reload")
    run("systemctl", "stop", "arthexis-mail.timer", "arthexis-mail.service")
    run("systemctl", "stop", SERVICE)
    evidence = Path(tempfile.mkdtemp(prefix=revision + "-", dir=BACKUPS))
    snapshot = evidence / "before.sqlite3" if old else None
    starting = False
    mutated = False
    try:
        if presentation:
            wait_stopped_writers()
        def record_backup():
            with journal.open("a") as stream:
                stream.write("\n" + json.dumps({"backup": str(snapshot) if snapshot else None,
                                               "evidence": str(evidence)}))
                stream.flush()
                os.fsync(stream.fileno())

        legacy = presentation and snapshot is not None and generation(DB) == 2
        if transition is not None and not legacy:
            raise CutoverBlocked("before_image_drift")
        if legacy:
            if transition is None:
                raise RuntimeError("legacy transition requires reviewed custody")
            import pwd
            inspect_store()
            try:
                with reservation_api.SQLiteReservation(DB, pwd.getpwnam("arthexis").pw_uid) as reservation:
                    reservation.snapshot(snapshot)
                    # Verify the separate custody image, never open a second
                    # live source descriptor while holding SQLite locks.
                    checked_db(snapshot)
                    record_backup()
                    candidate = prepare_presentation(target, snapshot, attempt=transition)
                    if candidate is None:
                        raise CutoverBlocked("candidate_validation_failed")
                    try:
                        candidate_digest = install_candidate(candidate, reservation)
                    finally:
                        # A refusal before os.replace leaves the live DB intact.
                        mutated = reservation.replaced
                # New inode, still behind the durable writer-start gate.
                if fingerprint(DB) != candidate_digest:
                    raise CutoverBlocked("candidate_install_failed")
            except reservation_api.ReservationError as error:
                code = str(error)
                if code == "store_drift":
                    code = "before_image_drift"
                if code not in ("before_image_drift", "writer_reservation_unavailable",
                                "foreign_store_handle", "holder_observation_unavailable",
                                "store_identity", "store_sidecars", "store_format", "reservation_lost",
                                "snapshot_identity", "snapshot_space", "snapshot_write",
                                "snapshot_mismatch", "candidate_identity", "candidate_mismatch"):
                    code = "candidate_install_failed"
                raise CutoverBlocked(code) from None
        else:
            if snapshot:
                inspect_store()
                backup(DB, snapshot)
            record_backup()
            mutated = True
            migrate(target, ["migrate", "--noinput"])
            migrate(target, ["seed"])
        checked_db(DB)
        point(str(target))
        starting = True
        release_writer_gate(revision)
        run("systemctl", "start", SERVICE)
        ready(target)
        run("systemctl", "enable", SERVICE)
    except Exception:
        # If stop or rollback fails, retain the pending marker for explicit
        # reconciliation; do not claim success or attempt automatic replay.
        if starting and not os.path.lexists(ROOT / ".writer-fence"):
            seal_writer_gate(revision)
        run("systemctl", "stop", SERVICE)
        if presentation and starting:
            raise RuntimeError("possible new writes; retain both images for recovery")
        if mutated:
            if presentation:
                require_stopped_writers()
            restore(snapshot, evidence)
        point(old)
        release_writer_gate(revision)
        if old:
            run("systemctl", "start", SERVICE)
            ready(old)
        else:
            run("systemctl", "disable", SERVICE)
        journal.rename(evidence / "rolled-back.json")
        sync_dir(ROOT)
        sync_dir(evidence)
        raise
    journal.rename(evidence / "activated.json")
    sync_dir(ROOT)
    sync_dir(evidence)
    print("activated")


MANIFEST = Path("/etc/gway-mcp-providers/arthexis.json")
PUBLIC = "arthexis-publications.socket"
DRIVE = "arthexis-drive.socket"


def atomic_file(path, data, *, mode=0o644):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
        out.flush()
        os.fchmod(out.fileno(), mode)
        os.fsync(out.fileno())
    os.replace(out.name, path)
    sync_dir(path.parent)


def registration(source):
    name = "publications" if presentation_release(source) else "drive"
    bridge = source / f"scripts/{name}-provider-bridge.py"
    if (bridge.is_symlink() or not bridge.is_file() or bridge.stat().st_uid
            or bridge.stat().st_mode & 0o022 or not os.access(bridge, os.X_OK)):
        raise RuntimeError("invalid provider executable")
    return dict(source_id="arthexis", revision=source.parent.name,
                executable=str(bridge), argv=[str(bridge)])


def discovery(source):
    binding = registration(source)
    requests = [
        dict(id=1, method="initialize", params=dict(protocolVersion="2025-03-26",
             capabilities={}, clientInfo=dict(name="activation", version="1"))),
        dict(method="notifications/initialized"), dict(id=2, method="tools/list")]
    raw = "".join(json.dumps(dict(jsonrpc="2.0", **r)) + "\n" for r in requests)
    result = subprocess.run(["/usr/sbin/runuser", "-u", "ubuntu", "--", "/usr/bin/env",
                             "-i", "PATH=/usr/bin:/bin", binding["executable"]],
                            input=raw, capture_output=True, text=True, timeout=20, check=True)
    first, second = map(json.loads, result.stdout.splitlines())
    tools = second["result"]["tools"]
    names = {"arthexis_drive_annual_" + suffix for suffix in
             ("index", "read", "draft", "publish", "bitacora_read", "bitacora_edit")}
    if (first["id"] != 1 or first["result"]["protocolVersion"] != "2025-03-26"
            or second["id"] != 2 or len(tools) != len(names)
            or {t["name"] for t in tools if t["inputSchema"]["type"] == "object"} != names):
        raise RuntimeError("unexpected publication catalog")
    return binding


def publish(source):
    if (ROOT / "current").resolve(strict=True) != source or not presentation_release(source):
        raise RuntimeError("unselected release")
    ready(source)
    run("systemctl", "is-active", "--quiet", PUBLIC)
    binding = discovery(source)
    atomic_file(MANIFEST, (json.dumps(binding) + "\n").encode())
    if json.loads(MANIFEST.read_bytes()) != binding:
        raise RuntimeError("provider readback failed")


def restrict_legacy_store():
    """Tighten a single owner-controlled regular file inside the private data root."""
    import pwd
    import stat

    uid = pwd.getpwnam("arthexis").pw_uid
    directory = os.open(DATA, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        parent = os.fstat(directory)
        if parent.st_uid != uid or stat.S_IMODE(parent.st_mode) != 0o700:
            raise RuntimeError("untrusted store directory")
        fd = os.open(DB.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            mode = stat.S_IMODE(info.st_mode)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_nlink != 1
                    or mode not in (0o600, 0o640, 0o644)):
                raise RuntimeError("unexpected legacy store permissions")
            if mode != 0o600:
                os.fchmod(fd, 0o600)
                os.fsync(fd)
            if not os.path.samestat(info, DB.lstat()) or stat.S_IMODE(os.fstat(fd).st_mode) != 0o600:
                raise RuntimeError("store identity changed")
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def inspect_store():
    import pwd
    info = DB.lstat()
    if not DB.is_file() or DB.is_symlink() or info.st_nlink != 1:
        raise CutoverBlocked("store_file_identity")
    if info.st_uid != pwd.getpwnam("arthexis").pw_uid or info.st_mode & 0o077:
        raise CutoverBlocked("store_owner_or_mode")
    if info.st_size < 512:
        raise CutoverBlocked("store_size_unsupported")
    if shutil.disk_usage(DATA).free < 8 * info.st_size:
        raise CutoverBlocked("store_space_insufficient")
    if any(os.path.lexists(str(DB) + suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise CutoverBlocked("store_sidecar_present")
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise CutoverBlocked("store_journal_mode")
    with DB.open("rb") as stream:
        if stream.read(20)[18:] != b"\x01\x01":
            raise CutoverBlocked("store_header_format")
    return info.st_dev, info.st_ino


def enabled(unit, verb):
    result = subprocess.run(["systemctl", verb, unit], capture_output=True, text=True, timeout=10)
    if result.stdout.strip() not in ("enabled", "disabled", "active", "inactive"):
        raise RuntimeError("ambiguous service state")
    return result.returncode == 0


def handoff(revision, *, controller=None):
    target = ROOT / "releases" / revision / "source"
    if not presentation_release(target):
        raise RuntimeError("expected 4.x release")
    pointer = ROOT / "current"
    old = pointer.resolve(strict=True) if pointer.is_symlink() else None
    registration(target)
    transition = None
    if old == target:
        if json.loads(MANIFEST.read_bytes()) != discovery(target):
            raise RuntimeError("unexpected active provider")
        return ready(target)
    if old:
        restrict_legacy_store()
        if generation(DB) == 2:
            transition = transition_attempt(target, old)
        identity = inspect_store()
        previous = PUBLIC if presentation_release(old) else DRIVE
        if (MANIFEST.is_symlink() or MANIFEST.stat().st_uid or MANIFEST.stat().st_mode & 0o022
                or json.loads(MANIFEST.read_bytes()) != registration(old)):
            raise RuntimeError("prior provider mismatch")
        ready(old)
        active = enabled(previous, "is-active")
        timer = enabled("arthexis-mail.timer", "is-active")
        timer_enabled = enabled("arthexis-mail.timer", "is-enabled")
    for name in (PUBLIC, "arthexis-publications@.service"):
        unit = target / "ansible/assets/systemd" / name
        if unit.is_symlink() or not unit.is_file() or unit.stat().st_uid or unit.stat().st_mode & 0o022:
            raise RuntimeError("untrusted unit")
        atomic_file(Path("/etc/systemd/system") / name, unit.read_bytes())
    run("systemctl", "daemon-reload")
    try:
        if old:
            if active:
                run("systemctl", "stop", previous)
            wait_stopped_writers(providers_only=True)
            if inspect_store() != identity:
                raise RuntimeError("store changed during drain")
        activate(revision, transition=transition, controller=controller)
    except Exception:
        if old and not os.path.lexists(ROOT / ".activation-pending") and pointer.resolve() == old:
            ready(old)
            if active:
                run("systemctl", "start", previous)
            run("systemctl", "enable" if timer_enabled else "disable", "arthexis-mail.timer")
            run("systemctl", "start" if timer else "stop", "arthexis-mail.timer")
            if json.loads(MANIFEST.read_bytes()) != registration(old):
                raise RuntimeError("rollback provider mismatch")
        raise
    # Once the web service has started, never restore over possible new writes.
    run("systemctl", "enable", "--now", PUBLIC)
    publish(target)
    if old and previous == DRIVE:
        run("systemctl", "disable", DRIVE)
    if not old:
        schedule_mail(target)
    if old:
        run("systemctl", "enable" if timer_enabled else "disable", "arthexis-mail.timer")
        run("systemctl", "start" if timer else "stop", "arthexis-mail.timer")


def main():
    if (len(sys.argv) not in (3, 5) or os.geteuid() != 0 or socket.gethostname().split(".")[0] != sys.argv[2]
            or not re.fullmatch(r"[a-f0-9]{40}", sys.argv[1])):
        raise SystemExit("exact ABB root and revision required")
    os.umask(0o077)
    fd = os.open(ROOT / ".activation.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(ROOT / ".activation-pending") or os.path.lexists(ROOT / ".writer-fence"):
            raise RuntimeError("previous activation must be reconciled")
        try:
            if len(sys.argv) == 5:
                handoff(sys.argv[1], controller=(sys.argv[3], sys.argv[4]))
            else:
                handoff(sys.argv[1])
        except Exception as error:
            # Bounded latest failure; read through the existing authorized
            # operator observation route. Never persist raw error text.
            reason = error.code if isinstance(error, CutoverBlocked) else "activation_failed"
            try:
                atomic_file(ROOT / ".activation-diagnostic.json",
                            (json.dumps({"schema": 1, "revision": sys.argv[1],
                                         "reason": reason}) + "\n").encode(), mode=0o600)
            except OSError:
                # Diagnostic custody failure must not change the deployment outcome.
                print("arthexis-cutover:diagnostic_unavailable", file=sys.stderr)
            print("arthexis-cutover:" + reason, file=sys.stderr)
            raise
        else:
            (ROOT / ".activation-diagnostic.json").unlink(missing_ok=True)
            sync_dir(ROOT)
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
