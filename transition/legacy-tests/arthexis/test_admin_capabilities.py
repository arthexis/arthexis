"""Disposable database acceptance of the owner capability inventory."""

import json

import pytest
from django.test import Client
from django.urls import reverse

from apps.demand import product_operations
from apps.governance.services import bootstrap_owner, recover_owner_locally
from apps.integrations.context import export_context
from tests.apps.integrations.test_context import _initialize, _provider, _rpc

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="inventory-owner")
    bootstrap_owner(actor=actor)
    return actor


def test_capability_contracts_and_read_results_match_fixture(owner, client):
    client.force_login(owner)
    url = reverse("admin:capability-inventory")
    provider = _provider(owner)
    _initialize(provider)
    response = client.get(url)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "Capability inventory" in response.content.decode()
    manifest = _rpc(provider, "tools/call", {
        "name": "arthexis_operation_catalog", "arguments": {},
    })["result"]["structuredContent"]
    assert json.loads(response.context["manifest"]) == manifest
    assert manifest["complete"] is False and manifest["live_provider"] is False
    for key, group in (("demand.product", product_operations.OPERATIONS),
                       ("demand.strategicitem", product_operations.STRATEGIC_OPERATIONS),
                       ("demand.dependencysnapshot", product_operations.DEPENDENCY_OPERATIONS)):
        page = client.get(url, {"group": key})
        assert page.status_code == 200
        assert json.loads(page.context["manifest"]) == product_operations.catalog(group)
    envelope = export_context(actor=owner, kind="workspace", resource_id=1)
    for name, args in (("arthexis_context_check", {"envelope": envelope}),
                       ("arthexis_skill_list", {}),
                       ("arthexis_skill_get", {"key": "workspace-context", "version": 1}),
                       ("arthexis_operation_catalog", {})):
        expected = _rpc(provider, "tools/call", {
            "name": name, "arguments": args,
        })["result"]["structuredContent"]
        response = client.post(url, {"operation": name, "arguments": json.dumps(args)})
        assert response.status_code == 200
        assert json.loads(response.context["result"]) == expected
    assert client.get(url, {"group": "django.orm"}).status_code == 400
    for operation, arguments in (("arthexis_skill_get", '{"key":"workspace-context","version":true}'),
                                 ("arthexis_skill_list", '{"actor_id":1}'),
                                 ("arthexis_product_revise", '{}')):
        assert client.post(url, {"operation": operation, "arguments": arguments}).status_code == 400
    assert client.post(url + "?group=demand.product", {
        "operation": "arthexis_skill_list", "arguments": "{}",
    }).status_code == 400


def test_boundary_cache_csrf_and_revocation(owner, django_user_model):
    url = reverse("admin:capability-inventory")
    client = Client(enforce_csrf_checks=True)
    for actor in (None, django_user_model.objects.create_user(username="ordinary-reader"),
                  django_user_model.objects.create_superuser(username="unrelated-reader")):
        if actor is not None:
            client.force_login(actor)
        response = client.get(url)
        assert response.status_code == (302 if actor is None else 403)
        assert "no-store" in response["Cache-Control"]
    client.force_login(owner)
    assert client.get(url).status_code == 200
    rejected = client.post(url, {"operation": "arthexis_skill_list", "arguments": "{}"})
    assert rejected.status_code == 403
    assert "no-store" in rejected["Cache-Control"]
    new_owner = django_user_model.objects.create_superuser(username="replacement")
    recover_owner_locally(owner_id=new_owner.pk, expected_epoch=1)
    assert client.get(url).status_code == 403
    assert "no-store" in client.get(url)["Cache-Control"]
    client.force_login(new_owner)
    assert client.get(url).status_code == 200
    assert "no-store" in client.get("/workbench/missing/").get("Cache-Control", "")
    public = Client()
    for route in ("/", "/docs/operator-guide.md"):
        assert public.get(route).status_code == 200
        assert public.head(route).status_code == 200
        assert public.post(route).status_code == 405
    assert public.get("/capabilities/").status_code == 404
    assert public.get("/health/").status_code == 200
    assert public.get("/ocpp/health/").status_code == 404
