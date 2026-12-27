from collections import Counter

import pytest
from django.core.management import call_command
from django.test import override_settings

from apps.annual.coverage import coverage
from apps.annual.feed import edition
from apps.annual.models import (
    Article,
    Revision,
    Review,
    FilmOpening,
    PeriodProduct,
    NotableBirth,
    AlmanacNote,
)


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_combined_reader(client):
    call_command("seed_annual")
    baseline = edition()
    for command in (
        "newsroom",
        "newsroom",
        "press",
        "games",
        "notices",
        "products",
        "supplements",
    ):
        call_command("seed_" + command)
    assert Article.objects.filter(seed__startswith="desk67/").count() == 74
    assert edition() == baseline
    assert Counter(r["unique_news"] for r in coverage()) == {1: 269, 2: 94, 3: 2}
    # Exercise the combined reader inside a rolled-back test transaction only.
    for item in Revision.objects.filter(article__published=0):
        Review.objects.create(revision=item, note="Test only")
    Article.objects.filter(published=0).update(published=1)
    for model in (FilmOpening, PeriodProduct, NotableBirth, AlmanacNote):
        model.objects.update(approved=True)
    rows = coverage()
    assert len(rows) == len(edition()["days"]) == 365
    assert sum(r["profiles"] for r in rows) == 2
    assert sum(r["unique_news"] for r in rows) == 545
    response = client.get("/1967?fecha=01-10")
    assert response.status_code == 200
    assert "Precios oficiales para el gas" in response.content.decode()
