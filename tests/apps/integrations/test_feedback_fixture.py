import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand.models import FeedbackCohort, FeedbackReceipt, FeedbackTriage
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
    assert rpc(name, args)["error"]["code"] == -32001
    assert rpc(name, args, other)["error"]["code"] == -32602
    approval = approve(name, args)
    assert FeedbackReceipt.objects.count() == 0
    assert rpc(name, {**args, "envelope": {**envelope, "summary": "Changed summary"},
                      "approval_id": approval})["error"]["code"] == -32001
    result = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == result
    assert FeedbackReceipt.objects.count() == 1
    cohort = FeedbackCohort.objects.get()
    name = "arthexis_feedback_triage"
    args = {"cohort_id": cohort.pk, "expected_number": 0, "reviewed_through_id": cohort.receipts.get().pk, "status": "reviewed",
            "demand_id": None, "issue_id": None, "record_id": None, "demand_kind": None,
            "reason": "Reviewed incident", "command_id": str(uuid4())}
    approval = approve(name, args)
    assert rpc(name, {**args, "status": "dismissed", "approval_id": approval})["error"]["code"] == -32001
    result = rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"]
    assert rpc(name, {**args, "approval_id": approval})["result"]["structuredContent"] == result
    assert FeedbackTriage.objects.count() == 1
    stale = {**args, "expected_number": 1, "command_id": str(uuid4())}
    stale_approval = approve(name, stale)
    later = {**envelope, "event_id": str(uuid4())}
    submit_name = "arthexis_feedback_submit_manual"
    submit_args = {"command_id": later["event_id"], "envelope": later}
    assert "result" in rpc(submit_name, {**submit_args, "approval_id": approve(submit_name, submit_args)})
    assert "error" in rpc(name, {**stale, "approval_id": stale_approval})
    assert FeedbackTriage.objects.count() == 1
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
