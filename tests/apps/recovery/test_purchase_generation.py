"""Purchase history survives two independent native recovery rehearsals."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

pytestmark = pytest.mark.reconciliation_e2e


@pytest.mark.parametrize("with_reversal,with_consumption", [(False, False), (True, False), (True, True)])
def test_purchase_archive_roundtrip(tmp_path, with_reversal, with_consumption):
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
        from apps.energy import purchases, reversals, payment_evidence, consumption
        from apps.energy.models import EnergyConsumptionReceipt
        from tests.apps.energy.test_consumption import REPORT_KEY, ATTR_KEY, bind
        from arthexis.reconciliation.generation_consumption import entries as consumption_entries
        from apps.energy.models import EnergyReversalReceipt
        from django.utils import timezone
        from tests.apps.energy.test_payment_evidence import KEY, signed
        from arthexis.reconciliation.generation_reversal import entries as reversal_entries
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
        with_reversal = os.environ["FIXTURE_REVERSAL"] == "1"
        mapping = "native-fixture-2-to-2-v6" if with_reversal else "native-fixture-2-to-2-v5"
        with_consumption = os.environ["FIXTURE_CONSUMPTION"] == "1"
        if with_consumption:
            mapping = "native-fixture-2-to-2-v7"
        call_command("migrate", verbosity=0, interactive=False)
        owner = get_user_model().objects.create_superuser(username="owner-" + str(index))
        bootstrap_owner(actor=owner)
        settings.ENERGY_PURCHASE_FIXTURE_ENABLED = True
        settings.ENERGY_CONSUMPTION_FIXTURE_ENABLED = True
        settings.ENERGY_REPORTS_FIXTURE_KEYS = {"reports-fixture": REPORT_KEY}
        settings.ENERGY_ATTRIBUTION_FIXTURE_KEYS = {"commerce-fixture": ATTR_KEY}
        def consumption_args(account):
            now = int(timezone.now().timestamp())
            return bind(dict(actor=owner, command_id=uuid4(),
                report=dict(source="reports-fixture", session_ref="a"*64, revision="b"*64,
                            status="finalized", energy_units=125000, ended_at=now-60, observed_at=now),
                attribution=dict(authority="commerce-fixture", account_id=account.pk, account_key=account.key,
                    namespace=str(OwnerState.objects.get().context_namespace), observed_at=now)))
        if index == 0:
            services.bootstrap_locally(owner_id=owner.pk)
            tariff = EnergyTariff.objects.create(code="fixture", price_mxn_per_kwh=Decimal("5"))
            account = CustomerAccount.objects.create(key="fixture", name="Fixture", tariff=tariff)
            purchase = purchases.record(actor=owner, account_id=account.pk, tariff_id=tariff.pk,
                price_units=50000, energy_units=200000, amount_cents=10000,
                provider="fixture", merchant="merchant-1", payment_id="payment-1",
                evidence_digest="a"*64, command_id=uuid4())
            if with_reversal:
                settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_ENABLED = True
                settings.ENERGY_PAYMENT_EVIDENCE_FIXTURE_KEYS = {("fixture", "merchant-1"): KEY}
                statement = dict(provider="fixture", merchant="merchant-1", payment_id="payment-1",
                    purchase_binding=payment_evidence.purchase_binding(purchase), currency="MXN",
                    status="partially_reversed", observed_at=int(timezone.now().timestamp()),
                    captured_cents=10000, refunded_cents=2000, charged_back_cents=0)
                first = reversals.record(actor=owner, purchase_id=purchase["receipt_id"],
                    expected_previous_id=None, statement=statement, signature=signed(statement), command_id=uuid4())
                statement = {**statement, "status": "reversed", "charged_back_cents": 8000,
                             "observed_at": statement["observed_at"]+1}
                reversals.record(actor=owner, purchase_id=purchase["receipt_id"],
                    expected_previous_id=first["receipt_id"], statement=statement,
                    signature=signed(statement), command_id=uuid4())
            if with_consumption:
                consumption.record(**consumption_args(account))
        else:
            path = root / f"normalized-{index-1}.sqlite3"
            report, archive, rows = inspect(path, _hash(path))
            assert report["mapping"] == mapping
            original = entries(rows)[0]
            original_reversals = reversal_entries(rows)
            original_consumption = consumption_entries(rows)
            assert len(original_consumption) == int(with_consumption)
            assert len(original_reversals) == (2 if with_reversal else 0)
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
            assert not EnergyReversalReceipt.objects.exists()
            assert not EnergyConsumptionReceipt.objects.exists()
            if with_consumption:
                assert HistoricalReference.objects.filter(kind="auxiliary", document=original_consumption[0]).count() == 1
                try:
                    consumption.record(**consumption_args(account))
                except GovernanceConflict as exc:
                    assert "already recorded" in str(exc)
                else:
                    raise AssertionError("Archived session recorded twice")
            assert LedgerEntry.objects.get(source=purchases.SOURCE).amount_mxn == Decimal("100.00")
            if with_reversal:
                assert list(LedgerEntry.objects.filter(source=reversals.SOURCE).order_by("pk")
                            .values_list("amount_mxn", flat=True)) == [Decimal("-20"), Decimal("-80")]
                for item in original_reversals:
                    assert HistoricalReference.objects.filter(kind="auxiliary", document=item).count() == 1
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
            assert result["mapping"] == mapping
            report, archive, rows = inspect(root / f"normalized-{index}.sqlite3", result["source_sha256"])
            evidence = entries(rows)
            assert len(evidence) == 1
            if index == 0:
                assert evidence[0]["data"]["origin_namespace"] == str(OwnerState.objects.get().context_namespace)
            else:
                assert evidence[0] == original
                assert reversal_entries(rows) == original_reversals
                assert consumption_entries(rows) == original_consumption
    """
    for index in range(3):
        directory = tmp_path / str(index)
        directory.mkdir()
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "arthexis.settings",
               "ARTHEXIS_DATA_DIR": str(directory), "ARTHEXIS_DATABASE_PATH": str(directory / "db.sqlite3"),
               "FIXTURE_ROOT": str(tmp_path), "FIXTURE_INDEX": str(index), "FIXTURE_REVERSAL": str(int(with_reversal)),
               "FIXTURE_CONSUMPTION": str(int(with_consumption))}
        result = subprocess.run([sys.executable, "-c", textwrap.dedent(script)],
                                cwd=Path(__file__).resolve().parents[3], env=env,
                                capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stdout + result.stderr
