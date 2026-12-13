"""Purchase history survives two independent native recovery rehearsals."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.reconciliation_e2e


def test_purchase_archive_roundtrip(tmp_path):
    script = """
        import django
        django.setup()
        import os
        import sqlite3
        from contextlib import closing
        from copy import deepcopy
        from decimal import Decimal
        from pathlib import Path
        from uuid import uuid4
        from django.conf import settings
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.db import connection
        from apps.configuration.codec import ConfigurationError, digest
        from apps.energy import purchases
        from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry, EnergyPurchaseReceipt
        from apps.governance.services import bootstrap_owner, GovernanceConflict
        from apps.governance.models import OwnerState
        from apps.recovery import generation, services
        from apps.recovery.models import HistoricalReference
        from arthexis.reconciliation.generation import inspect, _hash
        from arthexis.reconciliation.generation_purchase import entries, validate
        from arthexis.reconciliation.native_export import export_native

        root = Path(os.environ["FIXTURE_ROOT"])
        index = int(os.environ["FIXTURE_INDEX"])
        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="owner-" + str(index))
        bootstrap_owner(actor=owner)
        settings.ENERGY_PURCHASE_FIXTURE_ENABLED = True
        if index == 0:
            services.bootstrap_locally(owner_id=owner.pk)
            tariff = EnergyTariff.objects.create(code="fixture", price_mxn_per_kwh=Decimal("5"))
            account = CustomerAccount.objects.create(key="fixture", name="Fixture", tariff=tariff)
            purchases.record(actor=owner, account_id=account.pk, tariff_id=tariff.pk,
                price_units=50000, energy_units=200000, amount_cents=10000,
                provider="fixture", merchant="merchant-1", payment_id="payment-1",
                evidence_digest="a"*64, command_id=uuid4())
        else:
            path = root / f"normalized-{index-1}.sqlite3"
            report, archive, rows = inspect(path, _hash(path))
            assert report["mapping"] == "native-fixture-2-to-2-v5"
            original = entries(rows)[0]
            for mode in ("missing", "amount", "duplicate"):
                bad = deepcopy(rows)
                purchase_id = next(k for k, v in bad["auxiliary"].items() if v == original)
                if mode == "missing":
                    del bad["auxiliary"][purchase_id]
                elif mode == "amount":
                    bad["auxiliary"][purchase_id]["data"]["document"]["amount_cents"] = 9999
                else:
                    bad["auxiliary"][999999] = deepcopy(original)
                try:
                    validate(bad, namespace=archive["source"]["namespace"])
                except ConfigurationError:
                    pass
                else:
                    raise AssertionError("Invalid purchase history accepted: " + mode)
            args = dict(owner_id=owner.pk, source=path, expected_sha256=_hash(path),
                        expected_plan_digest=digest(report), confirm_disposable_clone=True)
            receipt = generation.apply_locally(**args)
            assert generation.apply_locally(**args).pk == receipt.pk
            assert not EnergyPurchaseReceipt.objects.exists()
            assert HistoricalReference.objects.filter(kind="auxiliary", document=original).count() == 1
            account = CustomerAccount.objects.get()
            assert not account.active and account.balance_kwh == Decimal("20.0000")
            assert LedgerEntry.objects.get().amount_mxn == Decimal("100.00")
            try:
                purchases.record(actor=owner, account_id=account.pk, tariff_id=account.tariff_id,
                    price_units=50000, energy_units=200000, amount_cents=10000,
                    provider="fixture", merchant="merchant-1", payment_id="payment-1",
                    evidence_digest="a"*64, command_id=uuid4())
            except GovernanceConflict as exc:
                assert "already recorded" in str(exc)
            else:
                raise AssertionError("Archived payment was issued twice")
        if index < 2:
            path = root / f"native-{index}.sqlite3"
            connection.ensure_connection()
            with closing(sqlite3.connect(path)) as target:
                connection.connection.backup(target)
            result = export_native(path, _hash(path), root / f"normalized-{index}.sqlite3",
                                   confirm_disposable_fixture=True)
            assert result["mapping"] == "native-fixture-2-to-2-v5"
            report, archive, rows = inspect(root / f"normalized-{index}.sqlite3", result["source_sha256"])
            evidence = entries(rows)
            assert len(evidence) == 1
            if index == 0:
                assert evidence[0]["data"]["origin_namespace"] == str(OwnerState.objects.get().context_namespace)
            else:
                assert evidence[0] == original
    """
    for index in range(3):
        directory = tmp_path / str(index)
        directory.mkdir()
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
               "ARTHEXIS_DATA_DIR": str(directory), "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3"),
               "FIXTURE_ROOT": str(tmp_path), "FIXTURE_INDEX": str(index)}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
