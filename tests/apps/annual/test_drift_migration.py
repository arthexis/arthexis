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
            Article, Bitacora, BitacoraArticle, BitacoraEditReceipt, BitacoraEntry, Campaign, Drift, DriftCampaign, DriftDerivedEvent, DriftHistoricalReference,
            Revision, NewsFocus, EditorialReceipt, TerminalDossier, TerminalAbility, SubscriberBitacora, SubscriberEntry,
        )
        from apps.annual.feed import edition
        from apps.annual.updates import updates

        executor = MigrationExecutor(connection)
        targets = [leaf for leaf in executor.loader.graph.leaf_nodes() if leaf[0] != "annual"]
        state = executor.migrate([*targets, ("annual", "0001_initial")])
        existing = tuple(state.apps.get_app_config("annual").get_models(include_auto_created=True))

        def corpus():
            # Materialize every pre-Drift row, including unpublished revisions and citations.
            return {
                model._meta.label: list(model.objects.order_by("pk").values_list())
                for model in existing
            }

        from apps.annual.management.commands.seed_annual import seed
        from apps.annual.archive import bundled
        seed(state.apps)
        owner = get_user_model().objects.create_user(username="fixture")
        campaign = Campaign.objects.create(owner=owner, epoch=1, name="A")
        private = Article.objects.create(edition_id="1967-01-01", campaign=campaign)
        expected = bundled()[0]
        before = corpus()
        tables = set(connection.introspection.table_names())

        def migrate():
            call_command("migrate", verbosity=0, interactive=False)
            assert corpus() == before

        migrate()
        assert not Revision.objects.exclude(polarity="").exists()
        baseline = edition(), updates()
        assert baseline[0] == expected and baseline[1]
        models = (Drift, DriftCampaign, DriftDerivedEvent, DriftHistoricalReference)
        assert set(connection.introspection.table_names()) - tables == {m._meta.db_table for m in (*models, NewsFocus, EditorialReceipt, Bitacora, BitacoraEntry, BitacoraArticle, BitacoraEditReceipt, TerminalDossier, TerminalAbility, SubscriberBitacora, SubscriberEntry, SubscriberEntry.revisions.through)}
        assert not EditorialReceipt.objects.exists() and not BitacoraEditReceipt.objects.exists()
        assert not Bitacora.objects.exists() and not BitacoraEntry.objects.exists() and not BitacoraArticle.objects.exists()
        assert not TerminalDossier.objects.exists() and not TerminalAbility.objects.exists()
        assert not SubscriberBitacora.objects.exists() and not SubscriberEntry.objects.exists()
        assert NewsFocus.objects.count() == 30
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
        assert corpus() == before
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
