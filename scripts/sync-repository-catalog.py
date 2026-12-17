#!/usr/bin/env python3
"""Bounded owner-local catalog refresh from gway-001 and ocpp-abb-1."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import time

ROOT = Path("/var/lib/gway-mcp-deploy")
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
       "-o", "ConnectTimeout=10", "ocpp-abb-1"]
APPLICATIONS = {"arthexis":"arthexis/arthexis", "agentops":"arthexis/gway-agent-ops",
                "lcd_sound":"arthexis/gway-lcd-sound", "odoo":"arthexis/odoo-gelectriic",
                "ocpp_reports":"arthexis/ocpp-reports"}
FIELDS = ("application","request_id","revision","state","exit_code","finished_at","declaration_sha256")


def receipts(target):
    if socket.gethostname().split(".")[0] != target or target not in ("gway-001","ocpp-abb-1"):
        raise ValueError("Unexpected receipt source.")
    paths = sorted(ROOT.glob("request-*.json"))
    if len(paths) > 2000:
        raise ValueError("Receipt source exceeds bounded scan.")
    rows = []
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8192:
            raise ValueError("Invalid receipt file.")
        row = json.loads(path.read_text())
        if row.get("application") not in APPLICATIONS or row.get("state") not in ("succeeded","failed"):
            continue
        if path.stem != "request-" + row["request_id"]:
            raise ValueError("Receipt filename mismatch.")
        rows.append({**{k:row[k] for k in FIELDS}, "target":target})
    return rows


def runtime_observation(repository, target, probe, reader, state):
    """A failed read invalidates the previous observation, never certifies health."""
    revision = None
    try:
        revision = reader()
        if not re.fullmatch(r"[0-9a-f]{40}", revision) or revision == "0"*40:
            raise ValueError("Invalid runtime identity")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        revision = None
    return {"repository": repository, "target": target, "probe": probe,
            "revision": revision, "runtime_state": state if revision else "unknown",
            "observed_at": datetime.now(timezone.utc).isoformat()}


def require(condition):
    if not condition:
        raise ValueError("Runtime not verified")


def agentops_revision():
    # On-demand CLI: inspect both installed entrypoint and provider manifest.
    # Never invoke AgentOps or start a provider.
    home = Path.home()
    root = home / ".local/share/gway-agent-ops"
    release = (root / "current").resolve(strict=True)
    require(release.parent == root / "releases")
    require((home / ".local/bin/agent").resolve(strict=True) == release / "bin/agent")
    path = Path("/etc/gway-mcp-providers/agentops.json")
    info = path.lstat()
    require(path.is_file() and not path.is_symlink() and info.st_uid == 0
            and not info.st_mode & 0o022 and info.st_size <= 8192)
    manifest = json.loads(path.read_text())
    require(manifest["source_id"] == "agentops" and manifest["revision"] == release.name)
    require(Path(manifest["executable"]).resolve(strict=True) == release / "bin/agent-mcp")
    require(os.access(release / "bin/agent-mcp", os.X_OK) and
            (root / "current").resolve(strict=True) == release)
    return release.name


def mcp_revision():
    release = Path("/opt/gway-mcp/current").resolve(strict=True)
    require(release.parent == Path("/opt/gway-mcp/releases"))
    require(json.loads((release / "manifest.json").read_text())["revision"] == release.name)
    env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}
    def pid():
        return int(subprocess.check_output(["systemctl", "--user", "show", "gway-remote-mcp.service",
            "-p", "MainPID", "--value"], env=env, text=True, timeout=5))
    first = pid()
    require(first > 0)
    args = Path(f"/proc/{first}/cmdline").read_bytes().split(b"\0")
    require(args[2:4] == [os.fsencode(release / "run.py"), b"mcp_http"])
    # Same fixed loopback initialization and existing owner-only EnvironmentFile
    # as the native MCP diagnostic; never expose credentials or invoke a tool.
    from urllib.request import Request, urlopen
    credential = Path.home() / ".config/gway-remote/mcp.env"
    require(credential.stat().st_mode & 0o077 == 0)
    tokens = [line.split("=", 1)[1].strip().strip('"').strip("'")
              for line in credential.read_text().splitlines()
              if line.startswith("GWAY_MCP_BEARER_TOKEN=")]
    require(len(tokens) == 1 and bool(tokens[0]) and not any(c.isspace() for c in tokens[0]))
    payload = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
               "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                          "clientInfo": {"name": "arthexis-catalog", "version": "1"}}}
    req = Request("http://127.0.0.1:8770/mcp", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + tokens[0], "Content-Type": "application/json",
                           "Accept": "application/json, text/event-stream"})
    with urlopen(req, timeout=5) as response:
        reply = json.loads(response.read(65537))
        require(response.status == 200 and reply.get("id") == 1 and "error" not in reply
                and reply["result"]["protocolVersion"] == "2025-03-26")
    require(pid() == first and Path("/opt/gway-mcp/current").resolve(strict=True) == release)
    return release.name


def arthexis_revision():
    from urllib.request import Request, urlopen
    release = Path("/opt/arthexis/current").resolve(strict=True)
    require(release.name == "source" and release.parent.parent == Path("/opt/arthexis/releases"))
    require(not os.path.lexists("/opt/arthexis/.activation-pending"))
    marker = release.parent / ".complete"
    require(marker.is_file() and not marker.is_symlink() and marker.stat().st_uid == 0
            and not marker.stat().st_mode & 0o022 and marker.read_text().strip() == release.parent.name)
    def pid():
        return int(subprocess.check_output(["systemctl", "show", "arthexis.service",
            "-p", "MainPID", "--value"], text=True, timeout=5))
    first = pid()
    require(first > 0 and Path(f"/proc/{first}/cwd").resolve(strict=True) == release)
    listeners = subprocess.check_output(["ss", "-H", "-lntp", "( sport = :8888 )"],
                                        text=True, timeout=5).splitlines()
    require(len(listeners) == 1 and "127.0.0.1:8888" in listeners[0].split()
            and f"pid={first}," in listeners[0])
    with urlopen(Request("http://127.0.0.1:8888/health/", headers={"Host": "arthexis.com"}), timeout=3) as response:
        require(response.status == 200 and json.load(response) == {"status": "ok"})
    require(pid() == first and Path("/opt/arthexis/current").resolve(strict=True) == release
            and not os.path.lexists("/opt/arthexis/.activation-pending"))
    return release.parent.name


def watchtower_processes(release):
    """Read pinned service processes without inspecting credentials or environment."""
    units = {"gway-mcp-gateway.service": "mcp_bearer_gateway",
             "gway-mcp-link.service": "mcp_link_http"}
    pids = []
    for unit, mode in units.items():
        subprocess.run(["systemctl", "is-active", "--quiet", unit], check=True, timeout=5)
        pid = int(subprocess.check_output(["systemctl", "show", unit, "-p", "MainPID", "--value"],
                                         text=True, timeout=5))
        require(pid > 1 and pid not in pids)
        # Same read-only process observation used by native deployment checks.
        args = subprocess.check_output(["ps", "-p", str(pid), "-o", "args="],
                                       text=True, timeout=5).split()
        require(args[:4] == ["/usr/bin/python3", "-I", str(release / "run.py"), mode])
        pids.append(pid)
    bridge = "gway-mcp-private-bridge.service"
    subprocess.run(["systemctl", "is-active", "--quiet", bridge], check=True, timeout=5)
    pid = int(subprocess.check_output(["systemctl", "show", bridge, "-p", "MainPID", "--value"],
                                     text=True, timeout=5))
    require(pid > 1 and pid not in pids)
    return (*pids, pid)


def watchtower_revision():
    """Reuse native deployment and routing health checks, without starting services."""
    from urllib.error import HTTPError
    from urllib.request import build_opener, ProxyHandler
    release = Path("/opt/gway-mcp/current").resolve(strict=True)
    require(release.parent == Path("/opt/gway-mcp/releases"))
    manifest = release / "manifest.json"
    info = manifest.lstat()
    require(manifest.is_file() and not manifest.is_symlink() and info.st_uid == 0
            and not info.st_mode & 0o022 and info.st_size <= 1048576)
    require(json.loads(manifest.read_text())["revision"] == release.name)
    first = watchtower_processes(release)
    opener = build_opener(ProxyHandler({}))
    url = "http://127.0.0.1:19012/.well-known/oauth-authorization-server"
    with opener.open(url, timeout=5) as response:
        require(response.status == 200 and response.geturl() == url)
        discovery = json.loads(response.read(65537))
    require(discovery["issuer"] == "https://remote.arthexis.com"
            and "S256" in discovery["code_challenge_methods_supported"])
    url = "http://127.0.0.1:19010/mcp"
    try:
        with opener.open(url, timeout=5):
            raise ValueError("Unexpected gateway status")
    except HTTPError as exc:
        require(exc.code == 405 and exc.geturl() == url)
    require(watchtower_processes(release) == first
            and Path("/opt/gway-mcp/current").resolve(strict=True) == release)
    return release.name


def runtime_rows():
    require(socket.gethostname().split(".")[0] == "gway-001")
    rows = [runtime_observation("arthexis/gway-agent-ops", "gway-001",
                               "agentops_active_entrypoint", agentops_revision, "not_applicable"),
            runtime_observation("arthexis/gway-remote", "gway-001",
                               "mcp_pinned_process", mcp_revision, "healthy")]
    # Reuse the existing pinned SSH route and existing arthexis service-user access.
    def abb():
        row = remote(["sudo", "-n", "-u", "arthexis", "/usr/bin/python3", "-", "--runtime-abb"],
                     Path(__file__).read_text(), timeout=25)
        require(type(row) is dict and row["target"] == "ocpp-abb-1"
                and row["repository"] == "arthexis/arthexis"
                and row["probe"] == "arthexis_pinned_process"
                and row["runtime_state"] == "healthy")
        return row["revision"]
    rows.append(runtime_observation("arthexis/arthexis", "ocpp-abb-1",
                                   "arthexis_pinned_process", abb, "healthy"))
    def watchtower():
        result = subprocess.run(SSH[:-1] + ["watchtower", "python3 - --runtime-watchtower"],
                                input=Path(__file__).read_text(), text=True, capture_output=True,
                                check=True, timeout=35)
        row = json.loads(result.stdout)
        require(type(row) is dict and row["repository"] == "arthexis/gway-remote"
                and row["target"] == "watchtower" and row["probe"] == "watchtower_pinned_processes"
                and row["runtime_state"] == "healthy")
        return row["revision"]
    rows.append(runtime_observation("arthexis/gway-remote", "watchtower",
                                   "watchtower_pinned_processes", watchtower, "healthy"))
    return rows


def remote(args, payload=None, timeout=60):
    result = subprocess.run(SSH + [shlex.join(args)], input=payload, text=True,
                            capture_output=True, check=True, timeout=timeout)
    return json.loads(result.stdout)



def read_observation(plan):
    """Call only the installed GWay local read adapter, with a bounded stdin."""
    bootstrap = (
        "import json,sys; from pathlib import Path; "
        "release=Path(sys.argv[1]); sys.path.insert(0,str(release)); "
        "from gway_remote.arthexis_observation_relay import collector_receipt; "
        "print(json.dumps(collector_receipt(json.loads(sys.stdin.read(16385))),allow_nan=False))"
    )
    release = Path("/opt/gway-mcp/current").resolve(strict=True)
    require(release.parent == Path("/opt/gway-mcp/releases")
            and re.fullmatch(r"[0-9a-f]{40}", release.name))
    for path in (release.parent.parent, release.parent, release, release / "gway_remote",
                 release / "gway_remote/arthexis_observation_relay.py",
                 release / "manifest.json"):
        info = path.lstat()
        require(not path.is_symlink() and info.st_uid == 0 and not info.st_mode & 0o022)
    require(json.loads((release / "manifest.json").read_text())["revision"] == release.name)
    result = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", bootstrap, str(release)],
                            input=json.dumps(plan), text=True, capture_output=True,
                            check=True, timeout=20)
    require(len(result.stdout.encode()) <= 16384
            and Path("/opt/gway-mcp/current").resolve(strict=True) == release)
    return json.loads(result.stdout)


def observation_cycle(remote_call, prefix, flags, state, *, reader=read_observation):
    """One bounded page inside the existing collector lock; no new scheduler."""
    require(socket.gethostname().split(".")[0] == "gway-001")
    require(state is not None)
    cursor_path = state / "observation-cursor"
    after = 0
    if cursor_path.exists() or cursor_path.is_symlink():
        info = cursor_path.lstat()
        require(cursor_path.is_file() and not cursor_path.is_symlink()
                and info.st_uid == os.geteuid() and not info.st_mode & 0o077
                and info.st_size <= 32)
        after = int(cursor_path.read_text())
    require(0 <= after <= 2**53-1)
    command = prefix + ["observation_collect"]
    page = remote_call(command + ["pending", *flags, "--after-id", str(after)], timeout=10)
    require(type(page) is dict and set(page) == {"hints", "next_cursor"}
            and type(page["hints"]) is list and len(page["hints"]) <= 4)
    cursor = page["next_cursor"]
    require(cursor is None or (type(cursor) is int and after < cursor <= 2**53-1))
    previous = after
    for hint in page["hints"]:
        require(type(hint) is dict and set(hint) == {"execution_id", "expected_tail"}
                and type(hint["execution_id"]) is int and previous < hint["execution_id"] <= 2**53-1
                and (cursor is None or hint["execution_id"] <= cursor)
                and type(hint["expected_tail"]) is str and re.fullmatch(r"[0-9a-f]{64}", hint["expected_tail"]))
        previous = hint["execution_id"]
        admitted = remote_call(command + ["plan", *flags], json.dumps(hint), timeout=10)
        require(type(admitted) is dict and set(admitted) == {"plan", "association"})
        plan, association = admitted["plan"], admitted["association"]
        require(type(association) is dict and set(association) == {"id", "version"}
                and all(type(v) is int and v > 0 for v in association.values()))
        if plan is None:
            continue
        require(type(plan) is dict and set(plan) == {"execution_id", "expected_tail", "node",
                    "task_id", "repository", "operation", "timeout_seconds"}
                and plan["execution_id"] == hint["execution_id"]
                and plan["expected_tail"] == hint["expected_tail"] and plan["node"] == "gway-001"
                and plan["operation"] == "agentops.task_status" and plan["timeout_seconds"] == 15
                and type(plan["task_id"]) is str and re.fullmatch(r"[0-9a-f]{32}", plan["task_id"])
                and type(plan["repository"]) is str
                and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", plan["repository"]))
        try:
            receipt = reader(plan)
            result = remote_call(command + ["finish", *flags], json.dumps(
                {**hint, "association": association, "receipt": receipt}, allow_nan=False), timeout=10)
            require(type(result) is dict and result.get("execution_id") == hint["execution_id"]
                    and type(result.get("sequence")) is int and result.get("provider_authority") is False)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            # Do not retry an uncertain append. Re-plan on a subsequent cycle.
            print("Observation delivery unavailable; history retained.", file=sys.stderr)
    # Cursor is only scan progress. Existing lock serializes writers.
    import tempfile
    fd, name = tempfile.mkstemp(prefix=".observation-cursor-", dir=state)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(str(cursor or 0))
        os.replace(name, cursor_path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def sync(owner_id, epoch, *, state=None, work_repository=None, pending_only=False, observation_delivery=False):
    if socket.gethostname().split(".")[0] != "gway-001":
        raise ValueError("Wrong collector host.")
    flags = ["--owner-id",str(owner_id),"--owner-epoch",str(epoch),"--confirm-local-operator"]
    prefix = ["sudo","-n","-u","arthexis","env","ARTHEXIS_DATA_DIR=/var/lib/arthexis",
              "/opt/arthexis/current/.venv/bin/python","/opt/arthexis/current/manage.py"]
    if work_repository is not None:
        import runpy
        retirement = runpy.run_path(str(Path(__file__).with_name("retire-repository.py")))
        result = retirement["refresh_work"](remote, prefix, flags, work_repository)
        print("GitHub work refresh:", result, flush=True)
        return
    if observation_delivery:
        try:
            observation_cycle(remote, prefix, flags, state)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            print("Observation collector unavailable; prior evidence retained.", file=sys.stderr)
    import runpy
    retirement = runpy.run_path(str(Path(__file__).with_name("retire-repository.py")))
    pending = remote(prefix + ["repository_work", "pending"] + flags)
    if type(pending) is not list or len(pending) > 8 or any(type(i) is not int or i <= 0 for i in pending):
        raise ValueError("Invalid work refresh queue.")
    for repository_id in pending:
        try:
            retirement["refresh_work"](remote, prefix, flags, repository_id)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            print("Scoped GitHub work refresh unavailable.", file=sys.stderr)
    try:
        selected = remote(prefix + ["repository_work", "drive-pending"] + flags)
        if type(selected) is not list or len(selected) > 8:
            raise ValueError("Invalid issue Drive queue.")
        provider = retirement["work_provider"]()
        client = retirement["GitHub"]()
        retirement["owner"](client)
        for scope in selected:
            try:
                payload = provider["collect_drive_issue"](client, scope)
                remote(prefix + ["repository_work", "drive-finish"] + flags, json.dumps(payload))
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                print("Exact issue source unavailable; retained for retry.", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Issue Drive source collection unavailable.", file=sys.stderr)
    hinted = remote(prefix + ["repository_work", "hint-pending"] + flags)
    if type(hinted) is not list or len(hinted) > 4 or any(type(i) is not int or i <= 0 for i in hinted):
        raise ValueError("Invalid webhook refresh queue.")
    for repository_id in hinted:
        try:
            retirement["refresh_hints"](remote, prefix, flags, repository_id)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            print("GitHub hint refresh unavailable; retained for retry.", file=sys.stderr)
    try:
        writes = os.environ.get("ARTHEXIS_WEBHOOK_WRITES_ENABLED") == "1"
        webhook_prefix = list(prefix)
        if writes:
            webhook_prefix.insert(5, "ARTHEXIS_GITHUB_WEBHOOK_KEY_DIR=/var/lib/arthexis/webhook-keys")
        retirement["process_webhook_requests"](remote, webhook_prefix, flags,
                                               state=state, writes_enabled=writes)
        retirement["verify_webhook_deliveries"](remote, webhook_prefix, flags)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Webhook lifecycle observation unavailable.", file=sys.stderr)
    try:
        result = remote(prefix + ["repository_runtime"] + flags, json.dumps(runtime_rows()), timeout=30)
        print("Runtime observations:", result, flush=True)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Runtime collection unavailable; observations expire.", file=sys.stderr)
    if pending_only:
        return
    manifest = remote(prefix + ["repository_activity","--manifest"] + flags)
    if manifest["owner_epoch"] != epoch:
        raise ValueError("Owner epoch changed.")
    ids = {r["name"]:r["external_id"] for r in manifest["repositories"]}
    if len(ids) > 200 or not all(re.fullmatch(r"arthexis/[A-Za-z0-9_.-]+",n) for n in ids):
        raise ValueError("Unexpected catalog scope.")
    remote_rows = remote(["python3","-","--receipts","ocpp-abb-1"],Path(__file__).read_text())
    rows = receipts("gway-001") + remote_rows
    mapped = [{**r,"external_id":ids[APPLICATIONS[r["application"]]]} for r in rows
              if APPLICATIONS[r["application"]] in ids]
    for i in range(0,len(mapped),100):
        result = remote(prefix+["repository_deployment"]+flags,json.dumps(mapped[i:i+100]))
        print("Deployment receipts:",result,flush=True)
    if os.environ.get("ARTHEXIS_RETIREMENT_ENABLED") == "1":
        import runpy
        if state is None:
            raise ValueError("Retirement journal unavailable.")
        retirement = runpy.run_path(str(Path(__file__).with_name("retire-repository.py")))
        retirement["process"](remote, prefix, flags, state)
        manifest = remote(prefix + ["repository_activity", "--manifest"] + flags)
        if manifest["owner_epoch"] != epoch:
            raise ValueError("Owner epoch changed.")
        ids = {r["name"]:r["external_id"] for r in manifest.get("activity_repositories", manifest["repositories"])}
        if len(ids) > 200 or not all(re.fullmatch(r"arthexis/[A-Za-z0-9_.-]+",n) for n in ids):
            raise ValueError("Unexpected catalog scope.")
    else:
        ids = {r["name"]:r["external_id"] for r in manifest.get("activity_repositories", manifest["repositories"])}
    if not ids:
        print("CATALOG_SYNC_OK",flush=True)
        return
    activity = json.loads(subprocess.run(
        [sys.executable,str(Path(__file__).with_name("collect-repository-activity.py")),*ids],
        capture_output=True,text=True,check=True,timeout=180).stdout)
    if {r["name"]:r["external_id"] for r in activity} != ids or len(activity)!=len(ids):
        raise ValueError("GitHub identities changed.")
    for i in range(0,len(activity),100):
        result = remote(prefix+["repository_activity"]+flags,json.dumps(activity[i:i+100]))
        print("Repository activity:",result,flush=True)
    print("CATALOG_SYNC_OK",flush=True)


def webhook_cli(argv):
    """Owner-local command on the installed collector, with no secret inputs."""
    parser = argparse.ArgumentParser(prog="arthexis webhook")
    parser.add_argument("action", choices=("enable", "status", "disable"))
    parser.add_argument("repository")
    args = parser.parse_args(argv)
    if (socket.gethostname().split(".")[0] != "gway-001"
            or not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", args.repository)):
        parser.error("Invalid owner-local repository scope")
    config = Path.home() / ".config/arthexis/catalog-sync.env"
    try:
        info = config.lstat()
        if config.is_symlink() or not config.is_file() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe collector configuration")
        values = {}
        for line in config.read_text().splitlines():
            match = re.fullmatch(r"(ARTHEXIS_OWNER_ID|ARTHEXIS_OWNER_EPOCH)=([1-9][0-9]{0,15})", line)
            if match:
                if match[1] in values:
                    raise ValueError("Duplicate owner binding")
                values[match[1]] = match[2]
        flags = ["--owner-id", values["ARTHEXIS_OWNER_ID"], "--owner-epoch",
                 values["ARTHEXIS_OWNER_EPOCH"], "--confirm-local-operator"]
        result = remote(["sudo", "-n", "-u", "arthexis", "env", "ARTHEXIS_DATA_DIR=/var/lib/arthexis",
                         "/opt/arthexis/current/.venv/bin/python", "/opt/arthexis/current/manage.py",
                         "repository_webhook_collect", args.action, "--repository", args.repository, *flags])
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("Webhook operation unavailable.", file=sys.stderr)
        return 1


def main():
    if sys.argv[1:2] == ["webhook"]:
        return webhook_cli(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-id",type=int)
    parser.add_argument("--owner-epoch",type=int)
    parser.add_argument("--scheduled", action="store_true", help="Serve pending refreshes; full catalog at most hourly")
    parser.add_argument("--work-repository", type=int, help="Refresh only this GitHub repository ID; no deletion")
    parser.add_argument("--runtime-abb", action="store_true")
    parser.add_argument("--runtime-watchtower", action="store_true")
    parser.add_argument("--receipts",choices=["gway-001","ocpp-abb-1"])
    args = parser.parse_args()
    try:
        if args.runtime_watchtower:
            print(json.dumps(runtime_observation("arthexis/gway-remote", "watchtower",
                  "watchtower_pinned_processes", watchtower_revision, "healthy")))
            return 0
        if args.runtime_abb:
            require(socket.gethostname().split(".")[0] == "ocpp-abb-1")
            print(json.dumps(runtime_observation("arthexis/arthexis", "ocpp-abb-1",
                  "arthexis_pinned_process", arthexis_revision, "healthy")))
            return 0
        if args.receipts:
            print(json.dumps(receipts(args.receipts),separators=(",",":")))
            return 0
        if not args.owner_id or not args.owner_epoch or min(args.owner_id,args.owner_epoch)<1:
            parser.error("Explicit owner and epoch required.")
        import fcntl
        state = Path(os.environ.get("XDG_STATE_HOME",str(Path.home()/".local/state")))/"arthexis-catalog"
        state.mkdir(mode=0o700,parents=True,exist_ok=True)
        with (state/"refresh.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            marker = state / "last-full"
            pending_only = False
            if args.scheduled and marker.is_file():
                pending_only = 0 <= time.time() - marker.stat().st_mtime < 3600
            sync(args.owner_id,args.owner_epoch,state=state,work_repository=args.work_repository,
                 pending_only=pending_only, observation_delivery=(args.scheduled and
                      os.environ.get("ARTHEXIS_OBSERVATION_DELIVERY_ENABLED") == "1"))
            if args.scheduled and not pending_only and args.work_repository is None:
                marker.touch()
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print("Catalog refresh failed; previous observations retained.",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
