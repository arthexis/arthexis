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
        if method == "DELETE":
            self.deletes += 1
            self.present = False
            return 204, None
        return (200, {"id": 124 if self.replacement else 123,
                      "full_name": JOB["name"], "permissions": {"admin": True}}) if self.present else (404, None)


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
            return [{"command_id": JOB["command_id"], "state": state["phase"]}]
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
            return [{"command_id": JOB["command_id"], "state": state["phase"]}]
        if "claim" in args:
            state["phase"] = "uncertain"
            return JOB
        raise AssertionError("No verified receipt")
    with pytest.raises(OSError):
        provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    provider["process"](remote, [], [], tmp_path, client_factory=lambda: client)
    assert client.deletes == 1
