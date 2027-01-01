"""Optional compatibility lab with an adjacent GWay Remote source checkout.

No subprocess, deployment, installed registry, host account or network is used.
"""
from dataclasses import replace
from uuid import uuid4

import pytest

from tests.apps.governance.test_operator_sessions import enrolled
from tests.apps.integrations.test_historical_provider import (
    DAY, PREFIX, PRINCIPAL, REV, draft, lab, publish, target, wire,
)

pytestmark = pytest.mark.django_db


def test_remote_catalog_and_owner_bound_round_trip(lab):
    pytest.importorskip("gway_remote")
    from gway_remote.mcp_federated_catalog import catalog_from_nodes, route_provider_call
    from gway_remote.mcp_gateway_federation import federated_tool_result
    from gway_remote.mcp_installed_providers import ARTHEXIS_MANIFEST
    from gway_remote.mcp_node_routing import canonical_catalog
    from gway_remote.mcp_source_registry import SourceRegistration, compose_source_catalog
    from gway_remote.node_exec_contract import RELAY_ONLY_NODE, abb_drive_registration

    # Only the OS attestation of the active release is outside this fixture.
    bridge = "/opt/arthexis/current/scripts/drive-provider-bridge.py"
    assert ARTHEXIS_MANIFEST == {"source_id": "arthexis", "executable": bridge, "argv": [bridge]}
    executable = bridge.replace("/current/", f"/releases/{REV}/source/")
    registration = SourceRegistration("arthexis", REV, executable, (executable,), "arthe", enabled=True)
    assert abb_drive_registration(registration)
    assert not abb_drive_registration(replace(registration, revision="b"*40))
    tools = wire("tools/list", {})["tools"]
    assert len(compose_source_catalog([], [registration], {"arthexis": tools})) == len(tools)
    node = RELAY_ONLY_NODE
    response = {"node": node, "providers": [{
        "node": node, "provider": registration.source_id, "revision": registration.revision,
        "status": "available", "supports_provider_read": True, "tools": tools,
    }]}
    declarations, routes = catalog_from_nodes([], {node: response})
    catalog, routes = canonical_catalog([], declarations, routes)
    prefix = "arthexis__" + PREFIX
    names = {item["name"] for item in catalog if item["name"].startswith(prefix)}
    assert names == {prefix + op for op in ("index", "read", "draft", "publish", "bitacora_read", "bitacora_edit")}
    for name in names:
        assert routes[name][:4] == (node, "arthexis", name.split("__")[1],
                                    "read" if name.endswith(("index", "read")) else "execute")

    def relay(destination, payload, *, trusted_scope, verified_principal):
        assert destination == node and payload["provider"] == "arthexis"
        assert "node" not in payload["arguments"]
        return wire("tools/call", {"name": payload["tool"], "arguments": payload["arguments"]},
                    trusted_scope, verified_principal)

    def route(op, arguments, scope="read", principal=PRINCIPAL):
        result = route_provider_call(
            routes, prefix + op, {"node": node, **arguments}, authorized_scope=scope,
            invoke=None, verified_principal=principal, invoke_principal=relay)
        reply = federated_tool_result(result, provider="arthexis")
        assert reply["isError"] is False
        return reply["structuredContent"]

    request = draft()
    with pytest.raises(PermissionError):
        route("draft", request)
    with pytest.raises(PermissionError):
        route("index", {"day": DAY}, principal=None)
    with pytest.raises(PermissionError):
        route("index", {"day": DAY, "principal": PRINCIPAL})
    receipt = route("draft", request, "execute")
    record = route("read", target(receipt))
    sign = publish(record)
    approved = route("publish", sign, "execute")
    assert approved == route("publish", sign, "execute")
    assert route("index", {"day": DAY})["articles"][-1]["published"] == 1

    chronology = {"bitacora": "laboratorio", "entry": ""}
    change = {**chronology, "command_id": str(uuid4()), "expected": "",
              "copy": {"title": "Laboratorio", "summary": "Cronología sintética.", "published": False},
              "review": "Cotejo sintético."}
    assert route("bitacora_read", chronology)["copy"] is None
    with pytest.raises(PermissionError):
        route("bitacora_edit", change)
    changed = route("bitacora_edit", change, "execute")
    assert changed == route("bitacora_edit", change, "execute")
    assert route("bitacora_read", chronology)["expected"] == changed["expected"]
