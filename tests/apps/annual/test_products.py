from datetime import date

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import override_settings

from apps.annual.models import PeriodProduct
from apps.annual.products import placements

pytestmark = pytest.mark.django_db


@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_editorial_schedule(client, django_assert_num_queries):
    call_command("seed_products")
    call_command("seed_products")
    assert PeriodProduct.objects.count() == 5
    assert placements() == {}
    PeriodProduct.objects.update(approved=True)
    with django_assert_num_queries(1):
        data = placements()
    assert data == placements()
    assert len(data["cards"]) == 5
    assert len(data["schedule"]) == 365
    assert (
        next(iter(data["schedule"])) == "01-01"
        and list(data["schedule"])[-1] == "12-31"
    )
    assert all(k >= "06-01" for k, v in data["schedule"].items() if v == "toyota4")
    assert {v for v in data["schedule"].values()} == set(data["cards"])
    assert all(not c["permission"] for c in data["cards"].values())
    assert client.get("/1967?fecha=12-27&drift=1").context["placements"] == data
    PeriodProduct.objects.update(source="javascript:alert(1)")
    assert placements() == {}


def test_historical_reproduction_requires_evidence_and_single_day():
    call_command("seed_products")
    row = PeriodProduct.objects.filter(key="blanco")
    with pytest.raises(IntegrityError), transaction.atomic():
        row.update(authentic=True, approved=True)
    with pytest.raises(IntegrityError), transaction.atomic():
        row.update(authentic=True, permission="https://example.org/permit")
    row.update(
        first=date(1967, 12, 31),
        authentic=True,
        permission="https://example.org/permit",
        approved=True,
    )
    data = placements()
    assert data["schedule"] == {"12-31": "blanco"}
    assert data["cards"]["blanco"]["permission"] == "https://example.org/permit"
