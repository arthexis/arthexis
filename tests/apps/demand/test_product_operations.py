import json
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.test import Client
from django.urls import reverse

from apps.configuration.codec import ConfigurationError
from apps.demand import product_operations, products
from apps.demand.models import Product, ProductRevision
from apps.governance.services import bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    actor = User.objects.create_superuser(username="owner")
    bootstrap_owner(actor=actor)
    return actor


def test_admin_and_adapter_share_catalog_operations(owner):
    client = Client()
    client.force_login(owner)
    url = reverse("admin:demand_product_operations")
    response = client.get(url)
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert b"arthexis_product_revise" in response.content
    args = {"key": "catalog", "expected_revision": 0, "command_id": str(uuid4()),
            "name": "Catalog", "lifecycle": "planned", "components": [],
            "metadata": {}, "metadata_schema_id": None}
    data = {"operation": "arthexis_product_revise", "arguments": json.dumps(args)}
    preview = client.post(url, data)
    assert preview.status_code == 200
    assert Product.objects.count() == 0
    fingerprint = preview.context["form"].initial["approval_digest"]
    assert client.post(url, {**data, "confirm": "on"}).status_code == 409
    assert client.post(url, {**data, "confirm": "on", "approval_digest": fingerprint}).status_code == 200
    adapter = product_operations.call(actor=owner, operation=data["operation"], arguments=args)
    assert adapter == products.describe(actor=owner, key="catalog")
    assert ProductRevision.objects.count() == 1
    assert client.post(reverse("admin:demand_product_add"), {"key": "bypass"}).status_code == 403
    assert client.post(reverse("admin:demand_product_change", args=(adapter["product_id"],)), {"key": "bypass"}).status_code == 403
    csrf = Client(enforce_csrf_checks=True)
    csrf.force_login(owner)
    assert csrf.post(url, {**data, "confirm": "on"}).status_code == 403


def test_owner_and_strict_argument_boundary(owner):
    client = Client()
    other = User.objects.create_superuser(username="other")
    url = reverse("admin:demand_product_operations")
    client.force_login(other)
    assert client.get(url).status_code == 403
    with pytest.raises(PermissionDenied):
        product_operations.call(actor=other, operation="arthexis_product_list", arguments={"after_id": 0, "limit": 5})
    with pytest.raises(ConfigurationError):
        product_operations.call(actor=owner, operation="arthexis_product_list", arguments={"after_id": False, "limit": 5})
    with pytest.raises(ConfigurationError):
        product_operations.call(actor=owner, operation="arthexis_product_list", arguments={"after_id": 0, "limit": 5, "actor": owner.pk})
    contracts = product_operations.catalog()
    assert len(contracts["operations"]) == 14
    assert len(product_operations.catalog(product_operations.STRATEGIC_OPERATIONS)["operations"]) == 11
    contracts["operations"][0]["input_schema"]["properties"]["limit"]["maximum"] = 999
    assert product_operations.catalog()["operations"][0]["input_schema"]["properties"]["limit"]["maximum"] == 100
    client.force_login(owner)
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    assert client.get(url).status_code == 403
