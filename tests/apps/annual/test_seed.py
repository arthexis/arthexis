import json
from importlib import resources

import pytest
from django.core.management import call_command

from apps.annual.feed import edition
from apps.annual.models import Article, Edition, Listing, Review


@pytest.mark.django_db
def test_replay_preserves_complete_public_projection(django_assert_num_queries):
    call_command("seed_annual")
    call_command("seed_annual")
    assert Edition.objects.count() == 365
    assert Article.objects.count() == Review.objects.count() == 463
    assert Listing.objects.count() == 60
    expected = json.loads(resources.files("arthexis").joinpath("annual.json").read_text())
    with django_assert_num_queries(3):
        assert edition() == expected
