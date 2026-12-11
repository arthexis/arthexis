import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from apps.configuration.models import Definition
from apps.governance.models import LocalOperationApproval, LocalOperationReceipt, OwnerState
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.integrations import owner_approval
from apps.integrations.owner_fixture import OwnerFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="local-operator")
    bootstrap_owner(actor=actor)
    return actor


def _provider(owner):
    state = OwnerState.objects.get(pk=1)
    p = OwnerFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(p)
    return p


def _call(p, name, args):
    return _rpc(p, "tools/call", {"name": "arthexis_" + name, "arguments": args})


def _approve(owner, name, args):
    op = "arthexis_" + name
    args = {**args, "command_id": str(uuid4())}
    preview = owner_approval.preview(actor=owner, operation=op, arguments=args)
    approval_id = owner_approval.approve(actor=owner, operation=op, arguments=args,
                                        expected_digest=preview["approval_digest"])
    return {**args, "approval_id": approval_id}


def _write(owner, p, name, args):
    params = _approve(owner, name, args)
    response = _call(p, name, params)
    assert "result" in response, response
    return response["result"]["structuredContent"], params


def test_configuration_and_governance_exact_receipts(owner, django_user_model):
    p = _provider(owner)
    catalog = _call(p, "operation_catalog", {})["result"]["structuredContent"]
    assert not catalog["complete"] and not catalog["live_provider"]
    names = {op["id"] for op in catalog["operations"]}
    assert "arthexis_recovery_diagnostics" in names
    assert not names.intersection({"arthexis_recovery_resume", "arthexis_recover_owner", "arthexis_deployment_apply"})
    doc = {"schema_version": 1, "kind": "record", "fields": [{"id": "note", "type": "string"}]}
    args = {"key": "local-schema", "document": doc}
    assert "error" in _call(p, "configuration_create", {**args, "command_id": str(uuid4())})
    created, params = _write(owner, p, "configuration_create", args)
    assert _call(p, "configuration_create", params)["result"]["structuredContent"] == created
    assert Definition.objects.count() == 1
    assert "error" in _call(p, "configuration_create", {**params, "key": "changed"})
    receipt = _call(p, "local_receipt", {"command_id": params["command_id"]})["result"]["structuredContent"]
    assert receipt["status"] == "completed" and receipt["result"] == created
    reviewed, _ = _write(owner, p, "configuration_review", {"definition_id": created["id"], "expected_version": created["version"]})
    revision, _ = _write(owner, p, "configuration_publish", {"definition_id": created["id"], "expected_version": reviewed["version"]})
    record, _ = _write(owner, p, "record_create", {"revision_id": revision["id"], "values": {"note": "one"}, "relations": {}, "native_node_id": None})
    recipient = django_user_model.objects.create_user(username="recipient")
    grant, _ = _write(owner, p, "delegation_grant", {"recipient_id": recipient.pk, "task": "record-review",
        "expires_at": (timezone.now() + timedelta(hours=1)).isoformat(),
        "capabilities": [{"operation": "configuration.record.read", "resource": f"record:{record['id']}"}]})
    _write(owner, p, "delegation_revoke", {"delegation_id": grant["id"], "expected_version": grant["version"]})
    account, _ = _write(owner, p, "account_link", {"provider": "fixture", "subject": "local-account"})
    _write(owner, p, "account_revoke", {"account_id": account["id"], "expected_version": account["version"]})
    assert LocalOperationReceipt.objects.count() == LocalOperationApproval.objects.count() == 8
    assert _call(p, "record_read", {"record_id": record["id"]})["result"]["structuredContent"]["values"] == {"note": "one"}


def test_manual_confirm_fixture_parity_and_epoch(owner, client, django_user_model, monkeypatch):
    p = _provider(owner)
    url = reverse("admin:owner-operations")
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.post(url, {"operation": "arthexis_recovery_diagnostics", "arguments": "{}"})
    expected = _call(p, "recovery_diagnostics", {})["result"]["structuredContent"]
    assert response.status_code == 200 and json.loads(response.context["result"]) == expected
    args = {"provider": "fixture", "subject": "manual", "command_id": str(uuid4())}
    data = {"operation": "arthexis_account_link", "arguments": json.dumps(args)}
    preview = json.loads(client.post(url, data).context["result"])
    assert not LocalOperationApproval.objects.exists()
    altered = {**data, "arguments": json.dumps({**args, "subject": "altered"}),
               "confirm": "on", "approval_digest": preview["approval_digest"]}
    assert client.post(url, altered).status_code == 409
    approved = client.post(url, {**data, "confirm": "on", "approve_only": "on", "approval_digest": preview["approval_digest"]})
    approval_id = json.loads(approved.context["result"])["approval_id"]
    result = _call(p, "account_link", {**args, "approval_id": approval_id})
    assert "result" in result
    assert LocalOperationReceipt.objects.count() == 1
    now = timezone.now()
    monkeypatch.setattr(timezone, "now", lambda: now + timedelta(minutes=16))
    assert "error" in _call(p, "account_link", {**args, "approval_id": approval_id})
    assert _call(p, "local_receipt", {"command_id": args["command_id"]})["result"]["structuredContent"]["status"] == "completed"
    new = django_user_model.objects.create_superuser(username="new-operator")
    recover_owner_locally(owner_id=new.pk, expected_epoch=1)
    assert client.get(url).status_code == 403
    assert "error" in _call(p, "local_receipt", {"command_id": args["command_id"]})
    assert _call(_provider(new), "local_receipt", {"command_id": args["command_id"]})["result"]["structuredContent"]["status"] == "not_recorded"
    with pytest.raises(PermissionDenied):
        owner_approval.execute(actor=new, operation="arthexis_account_link", arguments=args, approval_id=approval_id)
