from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.demand import products
from apps.demand.models import Product, ProductComponent, ProductRevision, Repository
from apps.governance.services import GovernanceConflict, bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalog(django_user_model):
    owner = django_user_model.objects.create_superuser(username="product-owner")
    bootstrap_owner(actor=owner)
    first = Repository.objects.create(external_id=101, name="owner/library")
    second = Repository.objects.create(external_id=102, name="owner/application", enabled=False)
    return owner, first, second


def command(owner, first, **overrides):
    args = dict(actor=owner, key="application", expected_revision=0, command_id=uuid4(),
                name="Application", lifecycle="planned", metadata={"kind": "service"},
                components=[{"key": "library", "repository_id": first.pk}])
    return {**args, **overrides}


def test_cross_repository_shared_component_and_history(catalog):
    owner, first, second = catalog
    args = command(owner, first, components=[
        {"key": "library", "repository_id": first.pk},
        {"key": "application", "repository_id": second.pk},
    ])
    original = products.revise(**args)
    assert products.revise(**{**args, "components": list(reversed(args["components"]))}) == original
    shared = products.revise(**command(owner, first, key="other"))
    assert shared["product_id"] != original["product_id"]
    retired = products.revise(**command(owner, first, expected_revision=1, lifecycle="retired"))
    assert retired["product_id"] == original["product_id"]
    assert products.describe(actor=owner, key="application", revision=1) == original
    assert products.describe(actor=owner, key="application") == retired
    assert ProductComponent.objects.count() == 4
    page = products.list_products(actor=owner, limit=1)
    assert page["products"][0]["lifecycle"] == "retired"
    assert products.list_products(actor=owner, after_id=page["next_cursor"])["products"][0]["key"] == "other"
    with pytest.raises(ConfigurationError):
        ProductRevision.objects.update(lifecycle="active")


def test_validation_replay_and_owner_epoch(catalog, django_user_model):
    owner, first, _ = catalog
    args = command(owner, first)
    products.revise(**args)
    with pytest.raises(GovernanceConflict):
        products.revise(**{**args, "name": "Changed"})
    with pytest.raises(GovernanceConflict):
        products.revise(**command(owner, first))
    with pytest.raises(ConfigurationError):
        products.revise(**command(owner, first, key="missing",
                                 components=[{"key": "unknown", "repository_id": 999999}]))
    assert not Product.objects.filter(key="missing").exists()
    with pytest.raises(ConfigurationError):
        products.revise(**command(owner, first, key="bad", expected_revision=False))
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        products.describe(actor=other, key="application")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        products.revise(**args)
    with pytest.raises(GovernanceConflict):
        products.revise(**{**args, "actor": other})
    assert ProductRevision.objects.count() == 1


def test_component_roles_preserve_legacy_replay_and_revision(catalog):
    from apps.demand.product_operations import call

    owner, first, second = catalog
    args = command(owner, first)
    old = products.revise(**args)
    classified = command(owner, first, expected_revision=1, components=[
        {"key": "library", "repository_id": first.pk, "role": "supporting", "purpose": " Shared library "},
        {"key": "application", "repository_id": second.pk, "role": "core", "purpose": "Runtime"},
    ])
    wire = {k: v for k, v in classified.items() if k != "actor"}
    wire.update(command_id=str(classified["command_id"]), metadata_schema_id=None)
    new = call(actor=owner, operation="arthexis_product_revise", arguments=wire)
    assert new["components"][1]["purpose"] == "Shared library"
    assert products.revise(**classified) == new
    assert products.revise(**args) == old
    assert products.describe(actor=owner, key="application", revision=1) == old
    assert "role" not in old["components"][0]
    assert call(actor=owner, operation="arthexis_product_describe",
                arguments={"key": "application", "revision": 1}) == old
    assert call(actor=owner, operation="arthexis_product_describe",
                arguments={"key": "application", "revision": None}) == new
    with pytest.raises(GovernanceConflict):
        products.revise(**{**classified, "components": [
            {**classified["components"][0], "role": "optional"}, classified["components"][1]]})


@pytest.mark.parametrize("fields", [
    {"role": "core"}, {"purpose": "Runtime"}, {"role": "invalid", "purpose": "Runtime"},
    {"role": "optional", "purpose": " "}, {"role": "supporting", "purpose": "x" * 241},
])
def test_invalid_component_classification(catalog, fields):
    owner, first, _ = catalog
    with pytest.raises(ConfigurationError):
        products.revise(**command(owner, first, components=[
            {"key": "library", "repository_id": first.pk, **fields}]))
    assert not Product.objects.exists()
