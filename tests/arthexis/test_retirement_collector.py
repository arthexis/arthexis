from pathlib import Path
import runpy
from uuid import uuid4

import pytest

provider = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/retire-repository.py"))
JOB = {"command_id": str(uuid4()), "name": "arthexis/disposable", "id": 123, "digest": "a"*64}


class GitHubFixture:
    def __init__(self):
        self.deletes = 0
        self.present = True
        self.replacement = False

    def call(self, method, path):
        if path == "user":
            return 200, {"login": "arthexis"}
        if "/issues?state=open" in path or "/pulls?state=open" in path:
            return 200, []
        if method == "DELETE":
            self.deletes += 1
            self.present = False
            return 204, None
        return (200, {"id": 124 if self.replacement else 123,
                      "full_name": JOB["name"], "permissions": {"admin": True}, "open_issues_count": 0}) if self.present else (404, None)


def test_delete_fixture_and_verify():
    client = GitHubFixture()
    receipt = provider["delete"](client, JOB)
    assert receipt["status"] == 204 and client.deletes == 1
    assert provider["verify_absent"](client, JOB)


def test_replaced_identity_never_deleted():
    client = GitHubFixture()
    client.replacement = True
    with pytest.raises(ValueError):
        provider["delete"](client, JOB)
    assert client.deletes == 0


def test_lost_callback_reconciles_without_redelete(tmp_path):
    client = GitHubFixture()
    state = {"phase": "queued", "fail": True}
    def remote(args, payload=None):
        if "pending" in args:
            return [{"command_id": JOB["command_id"], "state": state["phase"], "name": JOB["name"], "id": JOB["id"]}]
        if "scope" in args:
            return {"id": JOB["id"], "name": JOB["name"], "tracked": []}
        if "refresh" in args:
            return {"open_issues": 0, "open_pulls": 0}
        if "claim" in args:
            state["phase"] = "uncertain"
            return JOB
        if state["fail"]:
            raise OSError("lost callback")
        return {"command_id": JOB["command_id"], "state": "completed"}
    with pytest.raises(OSError):
        provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    state["fail"] = False
    provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    assert client.deletes == 1


def test_lost_delete_response_is_not_retried(tmp_path):
    client = GitHubFixture()
    original = client.call
    def interrupted(method, path):
        value = original(method, path)
        if method == "DELETE":
            raise OSError("lost response")
        return value
    client.call = interrupted
    state = {"phase": "queued"}
    def remote(args, payload=None):
        if "pending" in args:
            return [{"command_id": JOB["command_id"], "state": state["phase"], "name": JOB["name"], "id": JOB["id"]}]
        if "scope" in args:
            return {"id": JOB["id"], "name": JOB["name"], "tracked": []}
        if "refresh" in args:
            return {"open_issues": 0, "open_pulls": 0}
        if "claim" in args:
            state["phase"] = "uncertain"
            return JOB
        raise AssertionError("No verified receipt")
    with pytest.raises(OSError):
        provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    assert client.deletes == 1


def test_live_open_pull_blocks_deletion():
    client = GitHubFixture()
    original = client.call
    def opened(method, path):
        if "/pulls?state=open" in path:
            return 200, [{"id": 700, "number": 8, "state": "open", "base": {"repo": {"id": 123}, "sha": "b"*40},
                          "head": {"sha": "a"*40}, "updated_at": "2026-01-01T00:00:00Z"}]
        if "/issues?state=open" in path:
            return 200, [{"id": 701, "number": 8, "state": "open", "pull_request": {}}]
        status, data = original(method, path)
        if path.startswith(("repositories/", "repos/")) and data is not None:
            data["open_issues_count"] = 1
        return status, data
    client.call = opened
    with pytest.raises(ValueError, match="Open GitHub work"):
        provider["delete"](client, JOB)
    assert client.deletes == 0


def test_failed_live_read_blocks_deletion():
    client = GitHubFixture()
    original = client.call
    def failed(method, path):
        if "/issues?state=open" in path:
            return 503, None
        return original(method, path)
    client.call = failed
    with pytest.raises(ValueError, match="GitHub work read failed"):
        provider["delete"](client, JOB)
    assert client.deletes == 0


def test_incomplete_work_membership_blocks_deletion():
    client = GitHubFixture()
    original = client.call

    def incomplete(method, path):
        status, data = original(method, path)
        if path.startswith(("repositories/", "repos/")) and isinstance(data, dict):
            data["open_issues_count"] = 1
        return status, data

    client.call = incomplete
    with pytest.raises(ValueError, match="Incomplete or changed open work"):
        provider["delete"](client, JOB)
    assert client.deletes == 0


def test_webhook_inventory_only_reads_and_redacts():
    class Client(GitHubFixture):
        hooks = []
        def call(self, method, path):
            assert method == "GET"
            if "/hooks?" in path:
                return 200, self.hooks
            return super().call(method, path)
    client = Client()
    job = {"repository":JOB["name"],"repository_id":JOB["id"]}
    inspect = provider["inspect_webhook"]
    assert inspect(client, job) == ("absent",None)
    client.hooks = [{"id":9,"name":"web","active":True,"events":["pull_request","issues"],
        "config":{"url":"https://arthexis.com/webhooks/github/work/","content_type":"json",
                  "insecure_ssl":"0","secret":"fixture-only"}}]
    assert inspect(client,job) == ("unmanaged",9)
    client.hooks[0]["config"]["insecure_ssl"]="1"
    assert inspect(client,job) == ("conflict",None)
    client.replacement = True
    with pytest.raises(ValueError):
        inspect(client,job)


def test_webhook_executor_create_recover_disable(tmp_path):
    import json
    class Client(GitHubFixture):
        def __init__(self):
            super().__init__()
            self.hooks=[]
            self.creates=0
        def call(self, method, path, *, document=None):
            if method=="GET" and "/hooks?" in path:
                return 200,self.hooks
            if method=="POST":
                self.creates+=1
                assert document["events"]==["issues","pull_request"]
                assert document["config"]["insecure_ssl"]=="0"
                config={k:v for k,v in document["config"].items() if k!="secret"}
                self.hooks=[{"id":9,"name":"web","active":True,"events":document["events"],"config":config}]
                return 201,{"id":9}
            if method=="DELETE":
                assert path.endswith("/hooks/9")
                self.hooks=[]
                self.deletes+=1
                return 204,None
            return super().call(method,path)
    client=Client()
    job={"command_id":str(uuid4()),"repository":JOB["name"],"repository_id":JOB["id"],
         "action":"enable","phase":"pending","managed_hook_id":None}
    current=dict(job)
    fail_callback=True
    def remote(args,payload=None):
        nonlocal current
        phase=args[-1]
        data=json.loads(payload)
        assert data["command_id"]==current["command_id"]
        if phase=="claim":
            current={**current,"phase":"write_claimed"}
            return current
        if phase=="provision":
            assert len(data["material"])==64
            return {"repository_id":current["repository_id"],"generation":current["command_id"]}
        if phase=="check":
            return current
        if fail_callback:
            raise OSError("lost callback")
        return data
    run=provider["execute_webhook"]
    with pytest.raises(ValueError):
        run(remote,[],[],client,job,tmp_path,probe=lambda *args:True)
    assert client.creates==1
    assert "secret" not in (tmp_path/(job["command_id"]+".json")).read_text()
    fail_callback=False
    assert run(remote,[],[],client,current,tmp_path,probe=lambda *args:True)["code"]=="configured"
    assert client.creates==1
    current={**job,"command_id":str(uuid4()),"managed_hook_id":9}
    assert run(remote,[],[],client,current,tmp_path,probe=lambda *args:True)["code"]=="configured"
    assert client.creates==1
    current={**current,"command_id":str(uuid4()),"action":"disable"}
    assert run(remote,[],[],client,current,tmp_path,probe=lambda *args:True)["code"]=="absent"
    assert client.deletes==1


def test_webhook_claim_without_receipt_never_recreates(tmp_path):
    import json
    job={"command_id":str(uuid4()),"repository":JOB["name"],"repository_id":JOB["id"],
         "action":"enable","phase":"write_claimed","managed_hook_id":None}
    class Client(GitHubFixture):
        def call(self,method,path):
            assert method=="GET"
            if "/hooks?" in path:
                return 200,[]
            return super().call(method,path)
    def remote(args,payload=None):
        assert args[-1]=="finish"
        return json.loads(payload)
    assert provider["execute_webhook"](remote,[],[],Client(),job,tmp_path)["code"]=="uncertain"
