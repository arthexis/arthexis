"""Infrastructure projections preserve the fixture and provider boundaries."""
import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from apps.configuration.codec import canonical_json
from apps.deployments import services
from apps.integrations import operations
from apps.nodes.models import Node
from arthexis.workbench_infrastructure import infrastructure, deployment_detail
from tests.apps.deployments.test_plans import setup, _prepare, _freeze, _ingest, _probe  # noqa: F401

pytestmark = pytest.mark.django_db


def test_registry_is_not_live_health(setup, client, django_user_model):
    owner, _ = setup
    node = Node.objects.create(identifier="fixture-local", display_name="Local registry", role="control")
    args = {"scope": "nodes", "after_id": 0}
    data = infrastructure(actor=owner, **args)
    assert data["rows"][0]["active"] is True
    assert not data["provider_authority"] and not data["live_health"]
    assert operations.call(owner, "arthexis_workbench_infrastructure", args) == data
    assert infrastructure(actor=owner, scope="nodes", after_id=node.pk)["rows"] == []
    url = reverse("admin:workbench-infrastructure")
    assert client.get(url).status_code == 403
    client.force_login(owner)
    response = client.get(url)
    assert response.status_code == 200
    assert b"not probed" in response.content
    assert "no-store" in response["Cache-Control"]
    assert client.post(url).status_code == 405
    assert client.get(url, {"scope": "wrong"}).status_code == 400
    assert client.get(url, {"after_id": -1}).status_code == 400
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        infrastructure(actor=other, **args)


def test_plan_evidence_and_approval_validity(setup, client):
    args = _prepare(setup)
    owner = args["actor"]
    plan, _ = _freeze(args)
    params = {"plan_id": plan.pk}
    data = deployment_detail(actor=owner, **params)
    assert data["current"] and not data["approved"]
    assert not data["apply_available"] and not data["provider_authority"]
    assert data["evidence_kind"] == "fixture"
    assert "standard" not in canonical_json(data)
    assert operations.call(owner, "arthexis_workbench_deployment_detail", params) == data
    services.approve(actor=owner, plan_id=plan.pk, expected_digest=plan.digest)
    assert deployment_detail(actor=owner, **params)["approval_current"]
    assert infrastructure(actor=owner, scope="plans", after_id=0)["rows"][0]["recorded_approval"]
    client.force_login(owner)
    url = reverse("admin:workbench-deployment-detail", args=(plan.pk,))
    response = client.get(url)
    assert response.status_code == 200
    assert b"Simulated evidence only" in response.content
    assert b"Apply unavailable" in response.content
    assert client.post(url).status_code == 405
    _ingest(owner, "probe", _probe(args["catalog_id"], runtime="unhealthy"))
    changed = deployment_detail(actor=owner, **params)
    assert changed["approved"] and not changed["approval_current"]
    assert not changed["current"]
    assert client.get(reverse("admin:workbench-deployment-detail", args=(999999,))).status_code == 409
