"""Synthetic operator and editions. No production registration, traffic or credentials."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import socket
from uuid import uuid4

import pytest

from apps.annual import editor
from apps.annual.feed import public_revisions
from apps.annual.models import Article, Edition, EditorialReceipt, Review, Revision
from apps.base.codec import ConfigurationError, canonical_json
from apps.governance import operator_sessions
from apps.governance.models import GovernanceEvent, OwnerState
from apps.governance.services import GovernanceConflict, link_account
from apps.annual.publications import declarations
from apps.annual.publication_socket import accept_provider
from apps.annual.management.commands.publication_provider import publication_catalog_json, socket_result
from tests.apps.governance.test_operator_sessions import enrolled
from tests.apps.annual.test_publication_socket import REV, bridge

pytestmark = pytest.mark.django_db
DAY = "1967-08-03"
OTHER = "1967-08-04"
PREFIX = "arthexis_drive_annual_"
COPY = {"title": "Nota sintética", "body": "Contenido de laboratorio.", "place": "Lugar",
        "category": "Prueba", "provenance": "Cotejo sintético", "sources": ["https://example.org/a"]}


@pytest.fixture
def lab(enrolled):
    for day in (DAY, OTHER):
        Edition.objects.get_or_create(day=day)
    return enrolled


def draft():
    return dict(command_id=str(uuid4()), day=DAY, article=None, expected=0, copy=COPY)


def target(receipt):
    return {key: receipt[key] for key in ("day", "article", "version")}


def publish(record):
    return dict(command_id=str(uuid4()), day=DAY, article=record["article"], expected=record["version"],
                destination="historical", review="Cotejo de prueba", review_digest=record["review_digest"])


def wire(method, params, scope=None, principal=None):
    """Use the real bridge and socket admission, with a local pair instead of a node."""
    requests = [{"jsonrpc": "2.0", "id": 1, "method": "initialize"},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": method, "params": params}]
    source = io.BytesIO(b"".join(canonical_json(r).encode() + b"\n" for r in requests))
    sink = io.BytesIO()
    client, server = socket.socketpair()
    with client, server, server.makefile("rb") as stream, ThreadPoolExecutor(1) as pool:
        client.settimeout(5)
        server.settimeout(5)
        task = pool.submit(bridge.bridge, client, source, sink, revision=REV,
                           principal=principal, scope=scope)
        handler = accept_provider(server, stream, relay_uid=os.getuid(), revision=REV)
        for request in requests:
            assert json.loads(stream.readline()) == request
            response = socket_result(request, handler.handle(request))
            if response is not None:
                encode = publication_catalog_json if request["method"] == "tools/list" else canonical_json
                server.sendall(encode(response).encode() + b"\n")
        task.result(timeout=5)
    return json.loads(sink.getvalue().splitlines()[-1])["result"]


def test_static_discovery_and_socket_calls(lab, settings):
    tools = wire("tools/list", {})["tools"]
    assert len(tools) <= 64
    expected = {"index": True, "read": True, "draft": False, "publish": False,
                "bitacora_read": True, "bitacora_edit": False}
    annual = {t["name"].removeprefix(PREFIX): t for t in tools if t["name"].startswith(PREFIX)}
    assert {k: t["annotations"]["readOnlyHint"] for k, t in annual.items()} == expected
    for tool in annual.values():
        for schema in ("inputSchema", "outputSchema"):
            assert tool[schema]["additionalProperties"] is False
    request = {"name": PREFIX+"draft", "arguments": draft()}
    assert wire("tools/call", request)["isError"]
    assert wire("tools/call", request, "read", PRINCIPAL)["isError"]
    assert not EditorialReceipt.objects.exists()
    result = wire("tools/call", request, "execute", PRINCIPAL)
    assert not result["isError"] and result["structuredContent"] == json.loads(result["content"][0]["text"])
    settings.ANNUAL_MCP_PROFILE = "unknown"
    assert not any(t["name"].startswith(PREFIX) for t in declarations())
    assert wire("tools/call", request, "execute", PRINCIPAL)["isError"]


def test_history_and_replay(lab):
    owner, account, binding = lab
    writer, reader = provider(), provider(scope="read")
    request = draft()
    first = call(writer, "annual_draft", request)
    article = first["article"]
    assert first["published"] == 0 and not public_revisions().filter(article_id=article).exists()
    assert call(reader, "annual_index", {"day": DAY})["articles"][-1]["article"] == article
    record = call(reader, "annual_read", target(first))
    assert all(record[k] == v for k, v in COPY.items())
    sign = publish(record)
    assert rpc(reader, "annual_publish", sign)["error"]["code"] == -32001
    for change in ({"destination": "private"}, {"day": OTHER}, {"review": " "},
                   {"review_digest": "0"*64}, {"command_id": request["command_id"]}):
        assert "error" in rpc(writer, "annual_publish", {**sign, **change})
    assert not Review.objects.filter(revision_id=first["revision"]).exists()
    approved = call(writer, "annual_publish", sign)
    assert approved["published"] == 1
    assert public_revisions().get(article_id=article).pk == first["revision"]
    edit = {**draft(), "article": article, "expected": 1, "copy": {**COPY, "title": "Nueva versión"}}
    second = call(writer, "annual_draft", edit)
    assert second["version"] == 2 and second["published"] == 1
    assert rpc(writer, "annual_draft", {**edit, "command_id": str(uuid4())})["error"]["code"] == -32002
    assert rpc(writer, "annual_publish", {**sign, "command_id": str(uuid4())})["error"]["code"] == -32002
    assert public_revisions().get(article_id=article).title == COPY["title"]
    current = call(reader, "annual_read", target(second))
    call(writer, "annual_publish", publish(current))
    assert public_revisions().get(article_id=article).title == "Nueva versión"
    assert call(reader, "annual_read", target(first))["review"] == sign["review"]
    assert call(provider(), "annual_draft", request) == first
    assert call(provider(), "annual_publish", sign) == approved
    assert EditorialReceipt.objects.filter(binding=binding).count() == 4
    assert Revision.objects.filter(article_id=article).count() == 2
    assert GovernanceEvent.objects.filter(actor=owner, operator=binding.user, channel="mcp",
                                          operation="annual.draft").exists()
    with pytest.raises(ConfigurationError):
        EditorialReceipt.objects.all().delete()
    operator_sessions.revoke(binding_id=binding.pk, expected_epoch=account.owner_epoch)
    assert rpc(writer, "annual_publish", sign)["error"]["code"] == -32001


def test_reject_private_invalid_duplicate_or_unauthorized(lab):
    owner, _, _ = lab
    writer = provider()
    link_account(actor=owner, provider="gway-remote", subject="c"*24)
    assert rpc(provider("c"*24), "annual_index", {"day": DAY})["error"]["code"] == -32001
    assert rpc(writer, "annual_campaign", {"name": "Hidden"})["error"]["code"] == -32602
    state = OwnerState.objects.get()
    private = editor.campaign(state, "Synthetic")["campaign"]
    hidden = editor.draft(state, None, 0, DAY, private, None, COPY)
    assert "error" in rpc(writer, "annual_read", {"day": DAY, **{k: hidden[k] for k in ("article", "version")}})
    assert hidden["article"] not in [r["article"] for r in call(writer, "annual_index", {"day": DAY})["articles"]]
    for change in ({"principal": PRINCIPAL}, {"day": "1967-02-29"}, {"command_id": "no"},
                   {"campaign": private}, {"article": hidden["article"], "expected": 1}):
        assert "error" in rpc(writer, "annual_draft", {**draft(), **change})
    for bad in ([], ["http://example.org"], ["https://a@example.org"], ["https://example.org:xxxxx"],
                ["https://example.org/a", "https://EXAMPLE.org:443/a"]):
        args = {**draft(), "copy": {**COPY, "sources": bad}}
        assert rpc(writer, "annual_draft", args)["error"]["code"] == -32602
    assert not EditorialReceipt.objects.exists()
    created = call(writer, "annual_draft", draft())
    for change in ({"title": "nota SINTÉTICA  ", "body": "Otro"}, {"title": "Otro"}):
        assert rpc(writer, "annual_draft", {**draft(), "copy": {**COPY, **change}})["error"]["code"] == -32002
    assert call(writer, "annual_draft", {**draft(), "day": OTHER})["article"] != created["article"]


def test_failed_receipt_rolls_back_effect(lab, monkeypatch):
    def fail(**kwargs):
        raise GovernanceConflict("Synthetic failure")

    before = Article.objects.count()
    monkeypatch.setattr(EditorialReceipt.objects, "create", fail)
    assert rpc(provider(), "annual_draft", draft())["error"]["code"] == -32002
    assert Article.objects.count() == before


def test_bitacora_mcp_edit_is_explicit_owner_bound_and_replayable(lab, settings):
    from apps.annual.models import Bitacora, BitacoraEditReceipt

    target = {"bitacora": "laboratorio", "entry": ""}
    write = {**target, "command_id": str(uuid4()), "expected": "",
             "copy": {"title": "Cronología sintética", "summary": "Prueba.", "published": False},
             "review": "Cotejo del propietario."}
    writer = provider()
    reader = provider(scope="read")
    assert call(reader, "annual_bitacora_read", target)["copy"] is None
    assert rpc(reader, "annual_bitacora_edit", write)["error"]["code"] == -32001
    assert rpc(writer, "annual_bitacora_edit", {**write, "principal": PRINCIPAL})["error"]["code"] == -32602
    assert not Bitacora.objects.exists()
    result = call(writer, "annual_bitacora_edit", write)
    assert result == call(writer, "annual_bitacora_edit", write)
    assert call(reader, "annual_bitacora_read", target)["expected"] == result["expected"]
    assert BitacoraEditReceipt.objects.get().binding_id == lab[2].pk
    assert rpc(writer, "annual_bitacora_edit", {**write, "command_id": str(uuid4())})["error"]["code"] == -32002
    settings.ANNUAL_MCP_PROFILE = "unknown"
    assert rpc(writer, "annual_bitacora_edit", write)["error"]["code"] == -32602
    settings.ANNUAL_MCP_PROFILE = "campaigns"
    assert rpc(writer, "annual_bitacora_read", target)["error"]["code"] == -32602


PRINCIPAL = "a" * 24


def provider(principal=PRINCIPAL, scope="execute"):
    from apps.annual.publications import PublicationProvider
    instance = PublicationProvider(principal, scope)
    instance.handle(dict(jsonrpc="2.0", id=1, method="initialize"))
    return instance


def rpc(instance, operation, args):
    return instance.handle(dict(jsonrpc="2.0", id=2, method="tools/call",
                                params=dict(name="arthexis_drive_" + operation, arguments=args)))


def call(instance, operation, args):
    response = rpc(instance, operation, args)
    assert "result" in response
    return response["result"]["structuredContent"]
