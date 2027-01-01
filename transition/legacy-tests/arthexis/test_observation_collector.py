"""Hermetic integration of the existing minute collector and observation command."""
import json
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest


def collector():
    return runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/sync-repository-catalog.py"))


def test_observation_cycle_reuses_fixed_remote_command_and_scan_cursor(tmp_path, monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "gway-001")
    cycle = collector()["observation_cycle"]
    hint = {"execution_id": 7, "expected_tail": "a"*64}
    plan = {**hint, "node": "gway-001", "task_id": "b"*32, "repository": "example/engine",
            "operation": "agentops.task_status", "timeout_seconds": 15}
    association = {"id": 3, "version": 1}
    receipt = {"request_id": "c"*32}
    reader = Mock(return_value=receipt)
    remote = Mock(side_effect=[{"hints": [hint], "next_cursor": 9},
                               {"plan": plan, "association": association},
                               {"execution_id": 7, "sequence": 2, "provider_authority": False}])
    prefix = ["sudo", "-n", "-u", "arthexis", "manage.py"]
    flags = ["--owner-id", "1", "--owner-epoch", "1", "--confirm-local-operator"]
    cycle(remote, prefix, flags, tmp_path, reader=reader)
    reader.assert_called_once_with(plan)
    calls = remote.call_args_list
    assert calls[0].args[0] == prefix + ["observation_collect", "pending", *flags, "--after-id", "0"]
    assert calls[1].args[0] == prefix + ["observation_collect", "plan", *flags]
    assert json.loads(calls[1].args[1]) == hint
    assert calls[2].args[0] == prefix + ["observation_collect", "finish", *flags]
    assert json.loads(calls[2].args[1]) == {**hint, "association": association, "receipt": receipt}
    assert (tmp_path / "observation-cursor").read_text() == "9"
    remote.reset_mock(side_effect=True)
    remote.return_value = {"hints": [], "next_cursor": None}
    cycle(remote, prefix, flags, tmp_path, reader=reader)
    assert remote.call_args.args[0][-2:] == ["--after-id", "9"]
    assert (tmp_path / "observation-cursor").read_text() == "0"


def test_observation_cycle_denied_stale_or_mismatched_plan_never_reads(tmp_path, monkeypatch):
    monkeypatch.setattr("socket.gethostname", lambda: "gway-001")
    cycle = collector()["observation_cycle"]
    hint = {"execution_id": 7, "expected_tail": "a"*64}
    reader = Mock()
    page = {"hints": [hint], "next_cursor": None}
    association = {"id": 3, "version": 1}
    remote = Mock(side_effect=[page, {"plan": None, "association": association}])
    cycle(remote, [], [], tmp_path, reader=reader)
    reader.assert_not_called()
    plan = {**hint, "node": "gway-001", "task_id": "b"*32, "repository": "example/engine",
            "operation": "agentops.submit", "timeout_seconds": 15}
    remote = Mock(side_effect=[page, {"plan": plan, "association": association}])
    with pytest.raises(ValueError):
        cycle(remote, [], [], tmp_path, reader=reader)
    reader.assert_not_called()
    assert remote.call_count == 2


def test_observation_cycle_uncertain_append_is_not_retried(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setattr("socket.gethostname", lambda: "gway-001")
    cycle = collector()["observation_cycle"]
    hint = {"execution_id": 7, "expected_tail": "a"*64}
    plan = {**hint, "node": "gway-001", "task_id": "b"*32, "repository": "example/engine",
            "operation": "agentops.task_status", "timeout_seconds": 15}
    remote = Mock(side_effect=[{"hints": [hint], "next_cursor": None},
                               {"plan": plan, "association": {"id": 3, "version": 1}},
                               subprocess.TimeoutExpired("ssh", 10)])
    reader = Mock(return_value={"request_id": "c"*32})
    cycle(remote, [], [], tmp_path, reader=reader)
    reader.assert_called_once()
    assert remote.call_count == 3
    assert (tmp_path / "observation-cursor").read_text() == "0"
