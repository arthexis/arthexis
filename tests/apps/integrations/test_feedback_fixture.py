import json
from uuid import UUID, uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import feedback
from apps.demand.models import FeedbackReceipt, FeedbackTriage
from apps.governance.models import OwnerState
from apps.integrations.product_fixture import FeedbackFixtureProvider, ProductFixtureProvider
from apps.integrations.provider import FixturePrincipal
from tests.apps.demand.test_feedback import sample
from tests.apps.deployments.test_plans import setup
from tests.apps.integrations.test_context import _initialize, _rpc

pytestmark = pytest.mark.django_db


def test_feedback_owner_admission_and_exact_approval(sample, django_user_model):
    owner, envelope = sample
    state = OwnerState.objects.get(pk=1)
    principal = FixturePrincipal(owner.pk, state.epoch, state.context_namespace)
    fixture = FeedbackFixtureProvider(principal)
    other = ProductFixtureProvider(principal)
    _initialize(fixture)
    _initialize(other)
    manifest = _rpc(fixture, "tools/call", {"name": "arthexis_operation_catalog", "arguments": {}})["result"]["structuredContent"]
    tools = _rpc(fixture, "tools/list")["result"]["tools"]
    assert {op["id"]: op["input_schema"] for op in manifest["operations"]} == {tool["name"]: tool["inputSchema"] for tool in tools}
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_feedbackcohort_operations")

    def rpc(name, args, provider=fixture):
        return _rpc(provider, "tools/call", {"name": name, "arguments": args})

    def approve(name, args):
        data = {"operation": name, "arguments": json.dumps(args)}
        preview = client.post(url, data)
        assert preview.status_code == 200
        result = client.post(url, {**data, "confirm": "on", "approve_only": "on",
                                   "approval_digest": preview.context["form"].initial["approval_digest"]})
        assert result.status_code == 200
        return json.loads(result.context["result"])["approval_id"]

    envelope.update(kind="incident", code="availability", summary="Screen does not load")
    name = "arthexis_feedback_submit_manual"
    args = {"command_id": envelope["event_id"], "envelope": envelope}
    for operation in (name, "arthexis_feedback_triage"):
        assert operation not in {tool["name"] for tool in tools}
        assert rpc(operation, args)["error"]["code"] == -32602
        assert rpc(operation, args, other)["error"]["code"] == -32602
        assert client.post(url, {"operation": operation, "arguments": json.dumps(args)}).status_code == 400
    assert not FeedbackReceipt.objects.exists() and not FeedbackTriage.objects.exists()
    # Reconstruct a historical receipt through the domain fixture.
    feedback.submit_manual(actor=owner, command_id=UUID(envelope["event_id"]), envelope=envelope)
    receipt = FeedbackReceipt.objects.get()
    name = "arthexis_feedback_erase_text"
    args = {"receipt_pk": receipt.pk, "command_id": str(uuid4())}
    assert rpc(name, args)["error"]["code"] == -32001
    approval = approve(name, args)
    assert rpc(name, {**args, "receipt_pk": receipt.pk+1, "approval_id": approval})["error"]["code"] == -32001
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]["erased"]
    assert FeedbackReceipt.objects.count() == 1
    query = {"product_id": envelope["product_id"], "after_id": 0, "limit": 30}
    manual = client.post(url, {"operation": "arthexis_feedback_inbox", "arguments": json.dumps(query)})
    assert json.loads(manual.context["result"]) == rpc("arthexis_feedback_inbox", query)["result"]["structuredContent"]
    assert client.post(reverse("admin:demand_feedbackcohort_add"), {}).status_code == 403
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(owner)
    assert csrf.post(url, {"operation": name, "arguments": json.dumps(args)}).status_code == 403
    unrelated = django_user_model.objects.create_superuser(username="feedback-unrelated")
    client.force_login(unrelated)
    assert client.get(url).status_code == 403
