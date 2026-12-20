"""Private local transport preserves existing principal and revision binding."""
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
from threading import Thread

import pytest
from django.core.exceptions import PermissionDenied

from apps.integrations.drive_socket import accept_provider

REV = "a" * 40
PRINCIPAL = "b" * 24
ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("drive_bridge", ROOT / "scripts/drive-provider-bridge.py")
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


def test_real_socket_bridge_discovery():
    a, b = socket.socketpair()
    result = []
    def serve():
        with b, b.makefile("rb") as src:
            try:
                p = accept_provider(b, src, relay_uid=os.getuid(), revision=REV)
                result.append((p.principal, p.scope))
                for line in src:
                    reply = p.handle(json.loads(line))
                    if reply is not None:
                        b.sendall(json.dumps(reply).encode() + b"\n")
            except Exception as e:
                result.append(e)
    worker = Thread(target=serve)
    worker.start()
    messages = [
        {"jsonrpc":"2.0","id":1,"method":"initialize","params":{}},
        {"jsonrpc":"2.0","method":"notifications/initialized"},
        {"jsonrpc":"2.0","id":2,"method":"tools/list"},
    ]
    sink = io.BytesIO()
    with a:
        a.settimeout(3)
        bridge.bridge(a, io.BytesIO(b"".join(json.dumps(m).encode()+b"\n" for m in messages)),
                      sink, revision=REV, principal=PRINCIPAL, scope="read")
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert result == [(PRINCIPAL, "read")]
    first, second = map(json.loads, sink.getvalue().splitlines())
    assert first["result"]["protocolVersion"] == "2025-03-26"
    assert len(second["result"]["tools"]) == 38
    assert any(t["name"] == "arthexis_financial_evidence_review" and t["annotations"]["readOnlyHint"]
               for t in second["result"]["tools"])


@pytest.mark.parametrize("uid,hello", [
    (os.getuid()+1, {"revision":REV,"principal":PRINCIPAL,"scope":"read"}),
    (os.getuid(), {"revision":"c"*40,"principal":PRINCIPAL,"scope":"read"}),
    (os.getuid(), {"revision":REV,"principal":None,"scope":"execute"}),
    (os.getuid(), {"revision":REV,"principal":PRINCIPAL,"scope":"admin"}),
])
def test_reject_wrong_peer_revision_or_identity(uid, hello):
    a,b = socket.socketpair()
    with a,b,b.makefile("rb") as src:
        a.sendall(json.dumps(hello).encode()+b"\n")
        with pytest.raises(PermissionDenied):
            accept_provider(b,src,relay_uid=uid,revision=REV)

def test_socket_preserves_explicit_tool_rejection():
    from apps.integrations.management.commands.drive_provider import socket_result
    error = {"jsonrpc": "2.0", "id": 3, "error": {"code": -32001, "message": "Authority unavailable."}}
    response = socket_result({"method": "tools/call"}, error)
    assert response["id"] == 3
    assert response["result"]["isError"] is True
    assert json.loads(response["result"]["content"][0]["text"]) == error["error"]
    assert "structuredContent" not in response["result"]
    assert socket_result({"method": "tools/list"}, error) == error
    success = {"jsonrpc": "2.0", "id": 3, "result": {"isError": False}}
    assert socket_result({"method": "tools/call"}, success) == success


def test_production_command_serializes_full_discovery(monkeypatch):
    """Exercise the actual stdio encoder, not json.dumps in the socket fixture."""
    from types import SimpleNamespace
    from apps.configuration.codec import ConfigurationError, canonical_json
    from apps.integrations.management.commands.drive_provider import Command

    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "ping"},
    ]
    stdin = io.BytesIO(b"".join(json.dumps(r).encode() + b"\n" for r in requests))
    stdout = io.StringIO()
    monkeypatch.setattr("sys.stdin", SimpleNamespace(buffer=stdin))
    monkeypatch.delenv("GWAY_PROVIDER_PRINCIPAL", raising=False)
    monkeypatch.delenv("GWAY_PROVIDER_SCOPE", raising=False)
    Command(stdout=stdout).handle(private_socket=False)
    init, listing, ping = map(json.loads, stdout.getvalue().splitlines())
    assert init["id"] == 1 and ping == {"jsonrpc": "2.0", "id": 3, "result": {}}
    assert len(listing["result"]["tools"]) == 38
    tools = {t["name"]: t for t in listing["result"]["tools"]}
    for name, read_only in (("lookup", False), ("preview", True), ("start", False)):
        tool = tools["arthexis_drive_issue_" + name]
        assert tool["annotations"]["readOnlyHint"] is read_only
    assert tools["arthexis_drive_issue_start"]["inputSchema"]["properties"]["execution_mode"]["enum"] == ["automatic"]
    for name, read_only in (("declare", False), ("describe", True), ("inspect", False), ("binding_preview", True)):
        tool = tools["arthexis_drive_release_train_" + name]
        assert tool["annotations"]["readOnlyHint"] is read_only
        assert tool["annotations"]["openWorldHint"] is False
    assert len(stdout.getvalue().splitlines()[1].encode()) < 128 * 1024
    with pytest.raises(ConfigurationError, match="structural limits"):
        canonical_json(listing)
