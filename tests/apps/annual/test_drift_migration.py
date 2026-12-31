"""Exercise upgrade and full SQLite backup recovery on a disposable database."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


@pytest.mark.migration
def test_drift_upgrade_replay_and_restore(tmp_path):
    script = textwrap.dedent("""
        import sqlite3
        from contextlib import closing
        import django
        django.setup()
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from apps.annual.models import (
            Article, Campaign, Drift, DriftCampaign, DriftDerivedEvent, DriftHistoricalReference,
            Listing, Revision,
        )
        from apps.annual.feed import edition
        from apps.annual.updates import updates

        executor = MigrationExecutor(connection)
        targets = [leaf for leaf in executor.loader.graph.leaf_nodes() if leaf[0] != "annual"]
        executor.migrate([*targets, ("annual", "0001_initial")])
        call_command("seed_annual")
        owner = get_user_model().objects.create_user(username="fixture")
        campaign = Campaign.objects.create(owner=owner, epoch=1, name="A")
        private = Article.objects.create(edition_id="1967-01-01", campaign=campaign)
        baseline = edition(), updates()
        assert (len(baseline[0]["days"]), len(baseline[1]), Revision.objects.count(),
                Listing.objects.count()) == (365, 824, 831, 60)
        tables = set(connection.introspection.table_names())

        def migrate():
            call_command("migrate", verbosity=0, interactive=False)

        migrate()
        models = (Drift, DriftCampaign, DriftDerivedEvent, DriftHistoricalReference)
        assert set(connection.introspection.table_names()) - tables == {m._meta.db_table for m in models}
        assert all(not model.objects.exists() for model in models)
        drift = Drift.objects.create(number=1, owner=owner, epoch=1, name="Example",
                                     operator_description="Fixture", root_event="Sample", premise="Test")
        DriftCampaign.objects.create(drift=drift, campaign=campaign)
        DriftDerivedEvent.objects.create(drift=drift, article=private, role="trigger")
        original = Revision.objects.filter(article__campaign=None, number=1).first()
        DriftHistoricalReference.objects.create(drift=drift, article=original.article,
                                                 revision=original, reason="Sample")
        migrate()
        call_command("seed_annual")
        with closing(sqlite3.connect(":memory:")) as snapshot:
            connection.connection.backup(snapshot)
            Campaign.objects.create(owner=owner, epoch=1, name="After backup")
            assert Campaign.objects.count() == 2
            connection.close()
            connection.ensure_connection()
            snapshot.backup(connection.connection)
        migrate()
        connection.check_constraints()
        assert all(model.objects.count() == 1 for model in models)
        for model in models:
            model.objects.get().full_clean()
        assert Campaign.objects.get().pk == campaign.pk
        assert DriftDerivedEvent.objects.get().article_id == private.pk
        assert DriftHistoricalReference.objects.get().revision_id == original.pk
        assert (edition(), updates()) == baseline
        assert Revision.objects.count() == 831 and Article.objects.count() == 825
    """)
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "arthexis.settings",
        "ARTHEXIS_DATA_DIR": str(tmp_path),
        "ARTHEXIS_DATABASE_PATH": str(tmp_path / "annual.sqlite3"),
    }
    result = subprocess.run(
        [sys.executable, "-c", script], env=env, cwd=Path(__file__).resolve().parents[3],
        capture_output=True, text=True, timeout=150,
    )
    assert result.returncode == 0, result.stdout + result.stderr
