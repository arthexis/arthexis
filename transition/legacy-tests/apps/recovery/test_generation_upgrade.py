"""An ordinary within-generation upgrade retains previously accepted data."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest


pytestmark = pytest.mark.migration


def test_recovery_minor_upgrade_preserves_release(tmp_path):
    script = textwrap.dedent("""
        import django
        django.setup()
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connection
        from apps.base.models import SchemaGeneration
        from apps.governance.services import bootstrap_owner
        from apps.recovery import services
        from apps.recovery.models import GenerationImport, HistoricalReference, RecoveryState, Release

        # Construct a fresh fixture at the preceding recovery migration,
        # without reversing any existing database or generation marker.
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        targets = [leaf for leaf in executor.loader.graph.leaf_nodes() if leaf[0] not in ("recovery", "ocpp")]
        executor.migrate([*targets, ("recovery", "0001_initial"), ("ocpp", "0027_ocpp_permissiveness_defaults")])
        owner = get_user_model().objects.create_superuser(username="upgrade-owner")
        bootstrap_owner(actor=owner)
        first = services.bootstrap_locally(owner_id=owner.pk)
        before = services.export(actor=owner)
        assert list(SchemaGeneration.objects.values_list("generation", flat=True)) == [2]
        assert GenerationImport._meta.db_table not in connection.introspection.table_names()
        call_command("migrate", verbosity=0, interactive=False)
        assert list(SchemaGeneration.objects.values_list("generation", flat=True)) == [2]
        assert RecoveryState.objects.get().active_id == first.pk
        assert Release.objects.get(pk=first.pk).digest == first.digest
        assert services.export(actor=owner) == before
        assert not GenerationImport.objects.exists() and not HistoricalReference.objects.exists()
        assert services.diagnostics_locally()["release_valid"]
        assert not services.diagnostics_locally()["dispatch"]
    """)
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "upgrade.sqlite3")}
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
