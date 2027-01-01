import os
import subprocess
import sys
import textwrap
from pathlib import Path
import pytest

pytestmark = pytest.mark.migration


def test_retirement(tmp_path):
    script = textwrap.dedent("""
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from decimal import Decimal
        executor = MigrationExecutor(connection)
        leaves = executor.loader.graph.leaf_nodes()
        before = [leaf for leaf in leaves if leaf[0] not in ("cards", "energy", "ocpp")]
        before += [("cards", "0004_cardcredential_auto_learned"),
                   ("energy", "0003_customeraccount_ocpp_id_tag"), ("ocpp", "0027_ocpp_permissiveness_defaults")]
        executor.migrate(before)
        legacy = executor.loader.project_state(before).apps
        Account = legacy.get_model("energy", "CustomerAccount")
        Tariff = legacy.get_model("energy", "EnergyTariff")
        Ledger = legacy.get_model("energy", "LedgerEntry")
        Card = legacy.get_model("cards", "CardCredential")
        Attempt = legacy.get_model("cards", "AuthorizationAttempt")
        tariff = Tariff.objects.create(code="fixture", price_mxn_per_kwh=Decimal("4.2500"))
        account = Account.objects.create(key="fixture", name="Fixture", tariff=tariff,
                                         balance_kwh=Decimal("5.1250"))
        Ledger.objects.create(account=account, delta_kwh=Decimal("5.1250"),
                              amount_mxn=Decimal("21.78"), source="fixture")
        def reject():
            try:
                MigrationExecutor(connection).migrate(leaves)
            except RuntimeError as exc:
                assert "verified external custody" in str(exc)
            else:
                raise AssertionError("Populated technical schema retired")
            assert "cards_cardcredential" in connection.introspection.table_names()
            assert "cards_authorizationattempt" in connection.introspection.table_names()
            assert Ledger.objects.get().amount_mxn == Decimal("21.78")

        card = Card.objects.create(external_id="synthetic", account=account)
        reject()
        assert Card.objects.filter(pk=card.pk).exists()
        card.delete()
        attempt = Attempt.objects.create(presented_id="synthetic")
        reject()
        assert Attempt.objects.filter(pk=attempt.pk).exists()
        attempt.delete()
        Account.objects.filter(pk=account.pk).update(ocpp_id_tag="synthetic")
        reject()
        assert Account.objects.get(pk=account.pk).ocpp_id_tag == "synthetic"
        Account.objects.filter(pk=account.pk).update(ocpp_id_tag="")
        MigrationExecutor(connection).migrate(leaves)
        tables = connection.introspection.table_names()
        assert "cards_cardcredential" not in tables
        assert "cards_authorizationattempt" not in tables
        from apps.energy.models import CustomerAccount, LedgerEntry
        assert CustomerAccount.objects.get(pk=account.pk).balance_kwh == Decimal("5.1250")
        assert LedgerEntry.objects.get().amount_mxn == Decimal("21.78")
        assert CustomerAccount.objects.get(pk=account.pk).tariff_id == tariff.pk
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA table_info(energy_customeraccount)")
            assert "ocpp_id_tag" not in {row[1] for row in cursor.fetchall()}
            cursor.execute("PRAGMA foreign_key_check")
            assert cursor.fetchall() == []
    """)
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
           "ARTHEXIS_DATA_DIR": str(tmp_path),
           "ARTHEXIS_DATABASE_PATH": str(tmp_path / "retirement.sqlite3")}
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[3], env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
