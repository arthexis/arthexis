import json
from importlib import import_module, resources
from types import SimpleNamespace

import pytest
from django.db.migrations.executor import MigrationExecutor
from django.db import connection

from apps.annual.feed import edition
from apps.annual.models import Article, Edition, Listing, Review


@pytest.mark.django_db
def test_replay_preserves_complete_public_projection(django_assert_num_queries):
    seed = import_module("apps.annual.migrations.0002_import").seed
    apps = MigrationExecutor(connection).loader.project_state([("annual", "0002_import")]).apps
    seed(apps, SimpleNamespace(connection=connection))
    assert Edition.objects.count() == 365
    assert Article.objects.count() == Review.objects.count() == 463
    assert Listing.objects.count() == 60
    expected = json.loads(resources.files("arthexis").joinpath("annual.json").read_text())
    with django_assert_num_queries(3):
        assert edition() == expected
