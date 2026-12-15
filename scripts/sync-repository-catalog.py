#!/usr/bin/env python3
"""Bounded owner-local catalog refresh from gway-001 and ocpp-abb-1."""
import argparse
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


def remote(args, payload=None, timeout=60):
    result = subprocess.run(SSH + [shlex.join(args)], input=payload, text=True,
                            capture_output=True, check=True, timeout=timeout)
    return json.loads(result.stdout)


def sync(owner_id, epoch, *, state=None, work_repository=None, pending_only=False):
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
    parser.add_argument("--receipts",choices=["gway-001","ocpp-abb-1"])
    args = parser.parse_args()
    try:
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
                 pending_only=pending_only)
            if args.scheduled and not pending_only and args.work_repository is None:
                marker.touch()
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        print("Catalog refresh failed; previous observations retained.",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
