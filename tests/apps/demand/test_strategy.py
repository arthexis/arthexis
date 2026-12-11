from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.demand import products, strategy
from apps.demand.models import ProductRevision, StrategicItem, StrategicRevision
from apps.governance.services import GovernanceConflict, bootstrap_owner, recover_owner_locally

pytestmark = pytest.mark.django_db


def _args(owner, key, kind, parent_id=None, **changes):
    return {**dict(actor=owner, key=key, kind=kind, parent_id=parent_id, expected_revision=0,
                   title=key, outcome="A measurable outcome", criteria=["Verify outcome"], constraints=[],
                   lifecycle="planned", product_revision_ids=[], command_id=uuid4()), **changes}


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="strategy-owner")
    bootstrap_owner(actor=actor)
    return actor


def test_shared_product_trace_and_immutable_history(owner):
    products.revise(actor=owner, key="product", expected_revision=0, name="Product", lifecycle="active",
                    components=[], metadata={}, command_id=uuid4())
    product_revision = ProductRevision.objects.get(product__key="product").pk
    initiative = strategy.revise(**_args(owner, "initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "investment", "investment", initiative["item_id"],
                                         product_revision_ids=[product_revision]))
    feature = strategy.revise(**_args(owner, "feature", "feature", investment["item_id"],
                                      product_revision_ids=[product_revision]))
    args = _args(owner, "story", "story", feature["item_id"], product_revision_ids=[product_revision])
    story = strategy.revise(**args)
    assert strategy.revise(**args) == story
    assert story["delivery_status"] == "not_evaluated"
    assert story["product_revision_ids"] == feature["product_revision_ids"]
    with pytest.raises(GovernanceConflict):
        strategy.revise(**{**args, "outcome": "Different"})
    updated = strategy.revise(**{**args, "expected_revision": 1, "lifecycle": "archived",
                                 "command_id": uuid4(), "product_revision_ids": []})
    assert updated["item_id"] == story["item_id"]
    assert strategy.describe(actor=owner, key="story", revision=1) == story
    assert strategy.describe(actor=owner, key="story") == updated
    first = strategy.list_items(actor=owner, limit=2)
    second = strategy.list_items(actor=owner, after_id=first["next_cursor"])
    assert [x["key"] for x in first["items"] + second["items"]] == ["initiative", "investment", "feature", "story"]
    assert second["items"][-1]["lifecycle"] == "archived"
    with pytest.raises(ConfigurationError):
        StrategicRevision.objects.update(lifecycle="planned")


def test_owner_and_identity_boundaries(owner, django_user_model):
    root = strategy.revise(**_args(owner, "root", "initiative"))
    with pytest.raises(ConfigurationError):
        strategy.revise(**_args(owner, "bad", "story", root["item_id"]))
    with pytest.raises(ConfigurationError):
        strategy.revise(**_args(owner, "missing", "investment", root["item_id"], product_revision_ids=[999999]))
    assert StrategicItem.objects.count() == 1
    other = django_user_model.objects.create_superuser(username="unrelated")
    with pytest.raises(PermissionDenied):
        strategy.describe(actor=other, key="root")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    with pytest.raises(PermissionDenied):
        strategy.describe(actor=owner, key="root")
    assert strategy.describe(actor=other, key="root") == root
