from decimal import Decimal

import pytest

from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry
from apps.events.models import EventEnvelope
from apps.sigils.models import SigilRoot

pytestmark = pytest.mark.django_db


class DomainLinkTests:
    def test_commercial_records_keep_cross_domain_links(self) -> None:
        tariff = EnergyTariff.objects.create(
            code="standard",
            price_mxn_per_kwh=Decimal("4.25"),
        )
        account = CustomerAccount.objects.create(
            key="account-1",
            name="Account",
            tariff=tariff,
        )
        ledger = LedgerEntry.objects.create(
            account=account,
            delta_kwh=Decimal("10"),
            source="purchase",
        )
        event = EventEnvelope.objects.create(
            event_type="energy.purchase",
            producer="energy",
            payload={"accepted": True},
        )
        root = SigilRoot.objects.create(
            prefix="account",
            context_type="energy.CustomerAccount",
        )

        assert account.ledger_entries.get() == ledger
        assert event.payload["accepted"]
        assert root.context_type == "energy.CustomerAccount"
