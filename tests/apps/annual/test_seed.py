import json
from importlib import resources

import pytest
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, Edition, Listing, Review


@pytest.mark.django_db
def test_replay_preserves_complete_public_projection(django_assert_num_queries, settings):
    settings.PUBLIC_WEB = True
    fallback = edition()
    call_command("seed")
    call_command("seed_annual")
    assert Edition.objects.count() == 365
    assert Article.objects.count() == Review.objects.count() == 497
    assert Listing.objects.count() == 60
    expected = json.loads(resources.files("arthexis").joinpath("annual.json").read_text())
    with django_assert_num_queries(3):
        actual = edition()
    assert actual == fallback
    assert actual["agenda"] == expected["agenda"]
    added = []
    for day, original in expected["days"].items():
        assert actual["days"][day][:len(original)] == original
        added.extend(actual["days"][day][len(original):])
    assert len(added) == 34
    assert all(row["refs"] and row["credit"].startswith("Síntesis de Arthexis") for row in added)
    assert sum(row["section"] == "Semblanza reconstruida" for row in added) == 1
    assert len(actual["days"]["01-19"][-1]["refs"]) == 2
    assert "Diana Baca" in actual["days"]["11-24"][-1]["credit"]
    assert "1966-11-04" in actual["days"]["11-07"][-1]["credit"]
