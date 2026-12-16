"""Operator-side GitHub retirement. Credentials stay in the existing gh account."""
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from uuid import UUID


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHub:
    def __init__(self):
        self.token = subprocess.run(["gh", "auth", "token", "--hostname", "github.com"],
            check=True, text=True, capture_output=True, timeout=10).stdout.strip()
        if not self.token:
            raise ValueError("GitHub credential unavailable")
        self.opener = build_opener(NoRedirect())

    def call(self, method, path, *, document=None):
        req = Request("https://api.github.com/" + path, method=method,
                      data=json.dumps(document).encode() if document is not None else None, headers={
            "Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=20) as response:
                return response.status, json.loads(response.read(4194305)) if response.status in (200, 201) else None
        except HTTPError as exc:
            return exc.code, None


def validate(job):
    if (type(job) is not dict or set(job) != {"command_id", "name", "id", "digest"}
            or str(UUID(job["command_id"])) != job["command_id"]
            or not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", job["name"])
            or type(job["id"]) is not int or not 0 < job["id"] < 2**53
            or not re.fullmatch(r"[0-9a-f]{64}", job["digest"])):
        raise ValueError("Invalid retirement command")


def owner(client):
    code, data = client.call("GET", "user")
    if code != 200 or data.get("login") != "arthexis":
        raise ValueError("GitHub owner credential mismatch")


def verify_absent(client, job):
    owner(client)
    return (client.call("GET", f'repositories/{job["id"]}')[0] == 404
            and client.call("GET", f'repos/{job["name"]}')[0] == 404)


def work_provider():
    return runpy.run_path(str(Path(__file__).with_name("github-work.py")))


def refresh_work(remote, prefix, flags, repository_id, *, client_factory=GitHub):
    base = prefix + ["repository_work"]
    suffix = ["--repository-id", str(repository_id)] + flags
    scope = remote(base + ["scope"] + suffix)
    if scope["id"] != repository_id:
        raise ValueError("Work scope identity changed")
    client = client_factory()
    owner(client)
    document = work_provider()["collect"](client, scope)
    return remote(base + ["refresh"] + suffix, json.dumps(document))



def refresh_hints(remote, prefix, flags, repository_id, *, client_factory=GitHub):
    """Serve one compact hint batch through the existing collector."""
    base = prefix + ["repository_work"]
    suffix = ["--repository-id", str(repository_id)] + flags
    batch = remote(base + ["hint-scope"] + suffix)
    scope = batch["scope"]
    if scope["id"] != repository_id:
        raise ValueError("Hint scope identity changed")
    client = client_factory()
    owner(client)
    provider = work_provider()
    read = provider["collect"] if batch["full"] else provider["collect_exact_issues"]
    document = read(client, scope)
    return remote(base + ["hint-finish"] + suffix, json.dumps({
        "hint_ids": batch["hint_ids"], "full": batch["full"], "document": document}))


def delete(client, job):
    validate(job)
    owner(client)
    for path in (f'repositories/{job["id"]}', f'repos/{job["name"]}'):
        code, data = client.call("GET", path)
        if (code != 200 or data.get("id") != job["id"] or data.get("full_name") != job["name"]
                or data.get("permissions", {}).get("admin") is not True):
            raise ValueError("Repository identity or authority changed")
    live = work_provider()["collect"](client, {**job, "tracked": []})
    if live["issues"] or live["pulls"]:
        raise ValueError("Open GitHub work blocks retirement")
    code, _ = client.call("DELETE", f'repos/{job["name"]}')
    if code != 204:
        raise ValueError("Deletion not confirmed")
    return {**job, "status": 204, "verified_absent": False}


def save(path, value):
    """Private, durable local receipt; no secret stored."""
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def process(remote, prefix, flags, state, *, client_factory=GitHub):
    """One bounded queued request per refresh; uncertain requests only reconcile."""
    state = Path(state) / "retirements"
    state.mkdir(mode=0o700, exist_ok=True)
    info = state.lstat()
    if state.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe retirement journal")
    base = prefix + ["repository_retirement_collect"]
    pending = remote(base + ["pending"] + flags)
    if type(pending) is not list or len(pending) > 20:
        raise ValueError("Invalid retirement queue")
    for item in pending:
        command_id = str(UUID(item["command_id"]))
        if command_id != item["command_id"]:
            raise ValueError("Invalid retirement command")
        path = state / (command_id + ".json")
        suffix = ["--command-id", command_id] + flags
        if path.exists():
            if path.is_symlink() or path.stat().st_size > 8192:
                raise ValueError("Invalid retirement receipt")
            receipt = json.loads(path.read_text())
            job = {k: receipt[k] for k in ("command_id", "name", "id", "digest")}
            validate(job)
            if (job["command_id"] != command_id or receipt["status"] != 204
                    or item["state"] != "uncertain"):
                raise ValueError("Retirement receipt mismatch")
        elif item["state"] == "queued":
            client = client_factory()
            owner(client)
            refreshed = refresh_work(remote, prefix, flags, item["id"], client_factory=client_factory)
            if refreshed["open_issues"] or refreshed["open_pulls"]:
                raise ValueError("Open GitHub work blocks retirement")
            job = remote(base + ["claim"] + suffix)
            validate(job)
            if (job["command_id"] != command_id or job["id"] != item["id"]
                    or job["name"] != item["name"]):
                raise ValueError("Retirement claim mismatch")
            receipt = delete(client, job)
            save(path, receipt)
        elif item["state"] == "uncertain":
            # No successful deletion response on disk: never dispatch again.
            continue
        else:
            raise ValueError("Invalid retirement state")
        if not verify_absent(client_factory(), job):
            raise ValueError("Repository absence not verified")
        receipt["verified_absent"] = True
        save(path, receipt)
        result = remote(base + ["complete"] + suffix, json.dumps(receipt))
        if result != {"command_id": command_id, "state": "completed"}:
            raise ValueError("Retirement reconciliation unconfirmed")
        return


def inspect_webhook(client, job):
    """Bounded provider read only. Never return configuration or secret fields."""
    name, ident = job["repository"], job["repository_id"]
    if (not re.fullmatch(r"arthexis/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", name)
            or type(ident) is not int or not 0 < ident < 2**53):
        raise ValueError("Invalid webhook scope")
    owner(client)
    for path in (f"repositories/{ident}", f"repos/{name}"):
        code, data = client.call("GET", path)
        if (code != 200 or type(data) is not dict or data.get("id") != ident or data.get("full_name") != name
                or data.get("permissions", {}).get("admin") is not True):
            raise ValueError("Webhook authority unavailable")
    seen, matches = set(), []
    target = "https://arthexis.com/webhooks/github/work/"
    for page in range(1, 5):
        code, rows = client.call("GET", f"repos/{name}/hooks?per_page=50&page={page}")
        if code != 200 or type(rows) is not list or len(rows) > 50:
            raise ValueError("Webhook inventory unavailable")
        for row in rows:
            hook = row["id"]
            if type(hook) is not int or not 0 < hook < 2**53 or hook in seen:
                raise ValueError("Invalid webhook identity")
            seen.add(hook)
            config = row["config"]
            if type(config) is not dict or type(config.get("url")) is not str:
                raise ValueError("Invalid webhook configuration")
            if config.get("url") in (target, target.rstrip("/")):
                matches.append((hook, row.get("active") is True
                    and row.get("name") == "web" and sorted(row.get("events", [])) == ["issues", "pull_request"]
                    and config.get("url") == target and config.get("content_type") == "json"
                    and config.get("insecure_ssl") == "0"))
        if len(rows) < 50:
            break
    else:
        raise ValueError("Webhook inventory exceeds budget")
    if not matches:
        return "absent", None
    if len(matches) == 1 and matches[0][1]:
        return "unmanaged", matches[0][0]
    return "conflict", None


def process_webhook_requests(remote, prefix, flags, *, client_factory=GitHub, state=None, writes_enabled=False, probe=None):
    base = prefix + ["repository_webhook_collect"]
    if writes_enabled:
        state = Path(state) / "webhooks"
        state.mkdir(mode=0o700, exist_ok=True)
        info = state.lstat()
        if state.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe webhook journal")
    jobs = remote(base + ["pending"] + flags)
    if type(jobs) is not list or len(jobs) > 4:
        raise ValueError("Invalid webhook queue")
    for job in jobs:
        if (type(job) is not dict or set(job) != {"repository", "repository_id", "command_id", "action", "phase", "managed_hook_id"}
                or job["action"] not in ("enable", "disable")
                or str(UUID(job["command_id"])) != job["command_id"]):
            raise ValueError("Invalid webhook request")
        if writes_enabled:
            execute_webhook(remote, base, flags, client_factory(), job, state,
                            probe=probe or webhook_probe)
            continue
        if job["phase"] != "pending":
            continue
        try:
            code, hook = inspect_webhook(client_factory(), job)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            code, hook = "provider_unavailable", None
        remote(base + ["finish"] + flags, json.dumps({
            "command_id": job["command_id"], "code": code, "hook_id": hook}))


def webhook_probe(job, material=None):
    """Fixed TLS endpoint; no redirect and no secret in results."""
    import hashlib
    import hmac
    from uuid import uuid4
    target = "https://arthexis.com/webhooks/github/work"
    opener = build_opener(NoRedirect())
    def post(url, body, headers):
        try:
            with opener.open(Request(url, data=body, method="POST", headers=headers), timeout=10) as response:
                return response.status
        except HTTPError as exc:
            return exc.code
    for url in (target, target+"/"):
        if post(url, b"x"*131073, {"Content-Type":"application/json"}) != 413:
            return False
        if post(url, b"{}", {"Content-Type":"application/json"}) != 400:
            return False
        if material is not None:
            body = json.dumps({"repository":{"id":job["repository_id"],"full_name":job["repository"]}}).encode()
            headers = {"Content-Type":"application/json", "X-GitHub-Event":"ping",
                       "X-GitHub-Delivery":str(uuid4()),
                       "X-Hub-Signature-256":"sha256="+hmac.new(material.encode(),body,hashlib.sha256).hexdigest()}
            if post(url, body, headers) != 202:
                return False
    return True


def execute_webhook(remote, base, flags, client, job, state, *, probe=webhook_probe):
    """Approved owner-local writer. A claimed create is never blindly retried."""
    import secrets
    ident = job["command_id"]
    request = {"command_id": ident}
    def stage(phase, **fields):
        return remote(base + [phase] + flags, json.dumps({**request, **fields}))
    def finish(code, hook=None):
        return stage("finish", code=code, hook_id=hook)
    code, hook = inspect_webhook(client, job)
    managed = job["managed_hook_id"]
    path = state / (ident + ".json")
    if job["phase"] == "write_claimed":
        if job["action"] == "disable" and code == "absent":
            return finish("absent")
        if path.exists() and not path.is_symlink() and path.stat().st_size <= 2048:
            saved = json.loads(path.read_text())
            if (saved == {"command_id":ident,"hook_id":hook} and hook is not None
                    and code == "unmanaged" and job["action"] == "enable"):
                return finish("configured", hook)
        return finish("uncertain")
    if job["phase"] != "pending":
        raise ValueError("Unknown webhook phase")
    if job["action"] == "disable" and code == "absent":
        return finish("absent")
    if code == "unmanaged" and managed == hook and job["action"] == "enable":
        return finish("configured", hook)
    if code != "absent" and not (job["action"] == "disable" and code == "unmanaged" and managed == hook):
        return finish(code, hook)
    if job["action"] == "enable" and (managed is not None or not probe(job)):
        return finish("readiness_unavailable")
    claimed = stage("claim")
    if claimed != {**job, "phase":"write_claimed"}:
        raise ValueError("Webhook claim changed")
    try:
        if job["action"] == "enable":
            material = secrets.token_hex(32)
            receipt = stage("provision", material=material)
            if (receipt.get("repository_id") != job["repository_id"] or receipt.get("generation") != ident
                    or not probe(job, material)):
                raise ValueError("Webhook provisioning unconfirmed")
            if stage("check") != claimed or inspect_webhook(client, job) != ("absent", None):
                raise ValueError("Webhook authority changed")
            status, response = client.call("POST", f'repos/{job["repository"]}/hooks',
                document={"name":"web", "active":True, "events":["issues","pull_request"],
                          "config":{"url":"https://arthexis.com/webhooks/github/work/",
                                    "content_type":"json","insecure_ssl":"0","secret":material}})
            hook_id = response.get("id") if isinstance(response, dict) else None
            if status != 201 or type(hook_id) is not int or not 0 < hook_id < 2**53:
                raise ValueError("Webhook creation unconfirmed")
            save(path, {"command_id":ident,"hook_id":hook_id})
            if inspect_webhook(client, job) != ("unmanaged", hook_id):
                raise ValueError("Webhook inventory changed")
            return finish("configured", hook_id)
        if stage("check") != claimed or inspect_webhook(client, job) != ("unmanaged", managed):
            raise ValueError("Webhook authority changed")
        status, _ = client.call("DELETE", f'repos/{job["repository"]}/hooks/{managed}')
        if status != 204 or inspect_webhook(client, job) != ("absent", None):
            raise ValueError("Webhook deletion unconfirmed")
        return finish("absent")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        # Leave the durable claim for inventory-only recovery next cycle.
        raise ValueError("Webhook write requires reconciliation.") from None


def verify_webhook_deliveries(remote, prefix, flags, *, client_factory=GitHub):
    base = prefix + ["repository_webhook_collect"]
    jobs = remote(base+["awaiting-deliveries"]+flags)
    if type(jobs) is not list or len(jobs)>4:
        raise ValueError("Invalid delivery queue")
    for job in jobs:
        if (type(job) is not dict or set(job)!={"command_id","repository","repository_id","hook_id"}
                or str(UUID(job["command_id"]))!=job["command_id"]
                or type(job["hook_id"]) is not int or not 0<job["hook_id"]<2**53):
            raise ValueError("Invalid delivery scope")
        client = client_factory()
        if inspect_webhook(client, job) != ("unmanaged",job["hook_id"]):
            continue
        status, rows = client.call("GET", f'repos/{job["repository"]}/hooks/{job["hook_id"]}/deliveries?per_page=20')
        if status!=200 or type(rows) is not list or len(rows)>20:
            continue
        evidence = []
        for row in rows:
            if row.get("event") in ("issues","pull_request") and row.get("status_code")==202:
                guid = row["guid"]
                if str(UUID(guid)) != guid:
                    raise ValueError("Invalid delivery identity")
                evidence.append({"guid":guid,"event":row["event"]})
        if evidence:
            remote(base+["delivery"]+flags, json.dumps({"command_id":job["command_id"],
                "hook_id":job["hook_id"],"deliveries":evidence}))
