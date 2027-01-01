"""Guarded removal of the complete predecessor protocol schema."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.migration


def test_retire_protocol_models(tmp_path):
    script = textwrap.dedent("""
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from apps.energy.models import CustomerAccount, LedgerEntry
        from arthexis.reconciliation.legacy_ocpp_schema import LEGACY_OCPP_COLUMNS
        from decimal import Decimal

        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        predecessor = [leaf for leaf in leaves if leaf[0] != "ocpp"]
        predecessor.append(("ocpp", "0027_ocpp_permissiveness_defaults"))
        executor.migrate(predecessor)
        old = executor.loader.project_state(predecessor).apps
        Station = old.get_model("ocpp", "StationModel")
        station = Station.objects.create(vendor="Fixture", model="Fixture")
        account = CustomerAccount.objects.create(key="fixture", name="Fixture", balance_kwh=Decimal("1.2500"))
        ledger = LedgerEntry.objects.create(account=account, delta_kwh=Decimal("1.2500"),
                                            amount_mxn=Decimal("5.25"), source="fixture")
        try:
            MigrationExecutor(connection).migrate(leaves)
        except RuntimeError as exc:
            assert "verified external custody" in str(exc)
        else:
            raise AssertionError("Nonempty protocol schema retired")
        assert set(LEGACY_OCPP_COLUMNS) <= set(connection.introspection.table_names())
        assert Station.objects.filter(pk=station.pk).exists()
        assert LedgerEntry.objects.get(pk=ledger.pk).amount_mxn == Decimal("5.25")
        station.delete()  # Synthetic evidence only, in this disposable database.

        # Exercise the separate receipt guard with every technical table empty.
        User = old.get_model("auth", "User")
        Event = old.get_model("events", "EventEnvelope")
        Release = old.get_model("recovery", "Release")
        Receipt = old.get_model("recovery", "GenerationImport")
        actor = User.objects.create(username="fixture")
        release = Release.objects.create(
            sequence=1, snapshot={}, digest="a"*64, origin="fixture", actor=actor,
            owner_epoch=1, event=Event.objects.create(event_type="release", producer="fixture"),
        )

        def receipt(mapping, marker):
            return Receipt.objects.create(
                mapping=mapping, source_digest=marker*64, plan_digest="b"*64,
                report={"fixture": mapping}, report_digest="c"*64, release=release,
                actor=actor, owner_epoch=1,
                event=Event.objects.create(event_type="import", producer="fixture"),
            )

        retained = receipt("native-fixture-2-to-2-v4", "d")
        legacy = receipt("native-fixture-2-to-2-v3", "e")
        before = list(Receipt.objects.order_by("pk").values())
        try:
            MigrationExecutor(connection).migrate(leaves)
        except RuntimeError as exc:
            assert "Legacy native migration receipts" in str(exc)
        else:
            raise AssertionError("Protocol schema retired despite a dependent receipt")
        assert set(LEGACY_OCPP_COLUMNS) <= set(connection.introspection.table_names())
        assert list(Receipt.objects.order_by("pk").values()) == before
        assert LedgerEntry.objects.get(pk=ledger.pk).account_id == account.pk

        # Clear only the synthetic blocker in this disposable predecessor.
        legacy.delete()
        MigrationExecutor(connection).migrate(leaves)
        assert Receipt.objects.values().get(pk=retained.pk) == before[0]
        assert not any(t.startswith("ocpp_") for t in connection.introspection.table_names())
        assert CustomerAccount.objects.get(pk=account.pk).balance_kwh == Decimal("1.2500")
        assert LedgerEntry.objects.get(pk=ledger.pk).amount_mxn == Decimal("5.25")
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_key_check")
            assert cursor.fetchall() == []
            cursor.execute("PRAGMA integrity_check")
            assert cursor.fetchall() == [("ok",)]
        from django.apps import apps
        assert not list(apps.get_app_config("ocpp").get_models())
    """)
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "retirement.sqlite3")}
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
