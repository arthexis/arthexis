import json
from decimal import Decimal
from io import StringIO
from subprocess import CompletedProcess
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command

from apps.configuration.codec import ConfigurationError, digest
from apps.demand import accounting_evidence as accounting
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db
BILL = dict(id=1, company_id=[2, "private"], currency_id=[3, "MXN"], state="posted",
            move_type="in_invoice", amount_residual=Decimal("12.34"), payment_state="partial")
LINE = dict(id=4, company_id=[2, "private"], company_currency_id=[3, "MXN"],
            account_id=[5, "private"], parent_state="posted", balance=Decimal("-5.25"))


@pytest.fixture
def args(django_user_model):
    owner = django_user_model.objects.create_superuser(username="accounting-owner")
    bootstrap_owner(actor=owner)
    return dict(actor=owner, owner_epoch=1, company_id=2, kind="payables", limit=2)


def test_payables_and_credit_notes(args):
    credit = {**BILL, "id": 2, "move_type": "in_refund"}
    with patch.object(accounting, "_query", return_value=[BILL, credit]):
        result = accounting.read(**args)
    assert [row["direction"] for row in result["rows"]] == ["payable", "credit"]
    assert result["rows"][0]["residual_cents"] == 1234
    assert result["outstanding_payables_cents"] is None
    assert result["settled_unspent_cash_cents"] is None
    assert not result["completeness_verified"] and not result["spending_authorized"]
    assert "private" not in json.dumps(result)
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})


def test_empty_and_liquidity(args):
    with patch.object(accounting, "_query", return_value=[]):
        result = accounting.read(**args)
    assert result["rows"] == [] and result["source_read_succeeded"]
    assert result["outstanding_payables_cents"] is None
    with patch.object(accounting, "_query", return_value=[LINE]):
        result = accounting.read(**{**args, "kind": "liquidity"})
    assert result["rows"][0]["ledger_balance_cents"] == -525
    assert result["settled_unspent_cash_cents"] is None


def test_validation_and_owner(args, django_user_model):
    other = django_user_model.objects.create_superuser(username="other")
    with patch.object(accounting, "_query") as query:
        with pytest.raises(PermissionDenied):
            accounting.read(**{**args, "actor": other})
        with pytest.raises(ConfigurationError):
            accounting.read(**{**args, "owner_epoch": 2})
        query.assert_not_called()
    for rows in ([BILL, BILL], [{**BILL, "company_id": [3, "other"]}],
                 [{**BILL, "amount_residual": Decimal("0.001")}]):
        with patch.object(accounting, "_query", return_value=rows):
            with pytest.raises(ConfigurationError):
                accounting.read(**args)
    def changed(*unused):
        OwnerState.objects.filter(pk=1).update(epoch=2)
        return [BILL]
    with patch.object(accounting, "_query", side_effect=changed):
        with pytest.raises((ConfigurationError, PermissionDenied)):
            accounting.read(**args)


def test_existing_cli_contract(args):
    with patch.object(accounting.subprocess, "run", return_value=CompletedProcess([], 0, b'[]', b'')) as run:
        assert accounting._query(2, "payables", 2) == []
        argv = run.call_args.args[0]
        assert argv[0] == accounting.EXECUTABLE
        assert argv[argv.index("--model")+1] == "account.move"
        assert ["company_id", "=", 2] in json.loads(argv[argv.index("--domain")+1])
    with patch.object(accounting, "_query", return_value=[BILL]):
        out = StringIO()
        call_command("accounting_evidence", owner_id=args["actor"].pk,
                     owner_epoch=1, company_id=2, kind="payables", limit=2,
                     confirm_local_operator=True, stdout=out)
        assert json.loads(out.getvalue())["rows"][0]["residual_cents"] == 1234
