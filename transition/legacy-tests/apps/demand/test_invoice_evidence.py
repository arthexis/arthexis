import json
from decimal import Decimal
from io import StringIO
from unittest.mock import patch
from subprocess import CompletedProcess

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command

from apps.configuration.codec import ConfigurationError, digest
from apps.demand import invoice_evidence as invoices
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db
ROW = dict(Id=17, IdEmpresa=7072, UUID="00B836E1-565D-47AA-AE10-CA1FA66B458F",
           Total=Decimal("127.51"), Moneda="PESOS", Estatus="TIMBRADA",
           TipoComprobante="ingreso", LinkPDF="private", Email="private")


@pytest.fixture
def args(django_user_model):
    owner = django_user_model.objects.create_superuser(username="invoice-owner")
    bootstrap_owner(actor=owner)
    return dict(actor=owner, owner_epoch=1, company_id=7072, start="01-11-2026",
                end="30-11-2026", direction="R", limit=2)


def test_projection_and_cli(args):
    with patch.object(invoices, "_fetch", return_value=[ROW]) as fetch:
        result = invoices.read(**args)
        fetch.assert_called_once_with(7072, "01-11-2026", "30-11-2026", "R", 2)
        row = result["invoices"][0]
        assert row["gross_cents"] == 12751 and row["unpaid_cents"] is None
        assert not result["completeness_verified"] and not result["spending_authorized"]
        assert "private" not in json.dumps(result)
        assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
        out = StringIO()
        call_command("invoice_evidence", owner_id=args["actor"].pk, owner_epoch=1,
                     confirm_local_operator=True, company_id=7072, start=args["start"],
                     end=args["end"], direction="R", limit=2, stdout=out)
        assert json.loads(out.getvalue())["invoices"] == result["invoices"]


def test_reject_untrusted_and_invalid(args, django_user_model):
    other = django_user_model.objects.create_superuser(username="not-owner")
    with patch.object(invoices, "_fetch") as fetch:
        with pytest.raises(PermissionDenied):
            invoices.read(**{**args, "actor": other})
        for changes in (dict(owner_epoch=2), dict(limit=True), dict(end="31-12-2026")):
            with pytest.raises(ConfigurationError):
                invoices.read(**{**args, **changes})
        fetch.assert_not_called()
    for rows in ([ROW, ROW], [{**ROW, "IdEmpresa": 3}], [{**ROW, "Total": Decimal("1.001")}]):
        with patch.object(invoices, "_fetch", return_value=rows):
            with pytest.raises(ConfigurationError):
                invoices.read(**args)


def test_empty_and_foreign_currency(args):
    with patch.object(invoices, "_fetch", return_value=[]):
        result = invoices.read(**args)
        assert result["invoices"] == [] and result["source_read_succeeded"]
        assert not result["completeness_verified"]
    assert invoices._project({**ROW, "Moneda": "DOLARES"}, 7072)["gross_cents"] is None


def test_real_cli_contract():
    payload = b'[{"Total":127.51}]'
    with patch.object(invoices.subprocess, "run", return_value=CompletedProcess([], 0, payload, b"")) as run:
        assert invoices._fetch(7072, "01-11-2026", "30-11-2026", "R", 2) == [{"Total": Decimal("127.51")}]
        assert run.call_args.args[0] == [invoices.EXECUTABLE, "search", "--company-id", "7072",
            "--from", "01-11-2026", "--to", "30-11-2026", "--type", "R", "--limit", "2"]
