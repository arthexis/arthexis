"""Bounded native Odoo accounting reads, never an authorization to spend."""
import json
import subprocess
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.energy.purchases import _positive
from apps.governance.models import OwnerState
from apps.governance.services import authorize, local_operation

from .invoice_evidence import _unique

EXECUTABLE = "/usr/local/bin/odoo-domain"
LIMIT = 20
MAX_OUTPUT = 128 * 1024
KINDS = ("payables", "liquidity")
VENDOR_TYPES = ("in_invoice", "in_refund", "in_receipt")


def _query(company_id, kind, limit):
    domain = [["company_id", "=", company_id]]
    if kind == "payables":
        model = "account.move"
        domain += [["state", "=", "posted"], ["move_type", "in", list(VENDOR_TYPES)],
                   ["amount_residual", ">", 0]]
        fields = "id,company_id,currency_id,state,move_type,amount_residual,payment_state"
    else:
        model = "account.move.line"
        domain += [["parent_state", "=", "posted"], ["account_id.account_type", "=", "asset_cash"]]
        fields = "id,company_id,company_currency_id,account_id,parent_state,balance"
    argv = [EXECUTABLE, "--model", model, "--domain", json.dumps(domain),
            "--fields", fields, "--limit", str(limit), "--order", "id asc"]
    try:
        result = subprocess.run(argv, capture_output=True, check=True, timeout=25)
        if len(result.stdout) > MAX_OUTPUT:
            raise ConfigurationError("Accounting evidence exceeds response budget.")
        return json.loads(result.stdout, parse_float=Decimal, object_pairs_hook=_unique)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ConfigurationError("Odoo accounting evidence unavailable.") from exc


def _relation(value):
    if type(value) is not list or len(value) != 2 or type(value[1]) is not str:
        raise ConfigurationError("Invalid accounting relation.")
    _positive(value[0], 2**53-1)
    return value[0], value[1]


def _cents(value):
    try:
        if type(value) not in (Decimal, int, str):
            raise ValueError()
        amount = Decimal(value) * 100
        if not amount.is_finite() or abs(amount) > 10**12-1 or amount != amount.to_integral_value():
            raise ValueError()
        return int(amount)
    except (InvalidOperation, ValueError) as exc:
        raise ConfigurationError("Invalid exact MXN accounting amount.") from exc


def _project(row, company_id, kind):
    if type(row) is not dict or _relation(row.get("company_id"))[0] != company_id:
        raise ConfigurationError("Accounting company differs.")
    pk = row.get("id")
    _positive(pk, 2**53-1)
    ref = "odoo:" + digest({"company_id": company_id, "kind": kind, "id": pk})
    if kind == "payables":
        if row.get("state") != "posted" or row.get("move_type") not in VENDOR_TYPES:
            raise ConfigurationError("Unexpected payable record.")
        currency = "MXN" if _relation(row.get("currency_id"))[1] == "MXN" else None
        amount = _cents(row.get("amount_residual")) if currency else None
        if amount is not None and amount <= 0:
            raise ConfigurationError("Unexpected payable residual.")
        return dict(reference=ref, currency=currency, residual_cents=amount,
                    direction="credit" if row["move_type"] == "in_refund" else "payable",
                    payment_state=row.get("payment_state") if row.get("payment_state") in
                    ("not_paid", "partial", "in_payment", "paid", "reversed") else "unknown")
    if row.get("parent_state") != "posted":
        raise ConfigurationError("Unexpected liquidity record.")
    currency = "MXN" if _relation(row.get("company_currency_id"))[1] == "MXN" else None
    account = _relation(row.get("account_id"))[0]
    return dict(reference=ref, account_reference="odoo:" + digest({"company_id": company_id, "account_id": account}),
                currency=currency, ledger_balance_cents=_cents(row.get("balance")) if currency else None)


def read(*, actor, owner_epoch, company_id, kind, limit):
    _positive(company_id, 2**53-1)
    _positive(owner_epoch, 2**53-1)
    _positive(limit, LIMIT)
    if kind not in KINDS:
        raise ConfigurationError("Unsupported accounting evidence kind.")
    operation = "portfolio.accounting_evidence.read"
    auth = authorize(actor=actor, operation=operation, resource="portfolio")
    if auth.owner_epoch != owner_epoch:
        raise ConfigurationError("Owner epoch changed.")
    namespace = str(OwnerState.objects.get(pk=1).context_namespace)
    started = int(timezone.now().timestamp())
    raw = _query(company_id, kind, limit)
    if type(raw) is not list or len(raw) > limit:
        raise ConfigurationError("Invalid bounded accounting response.")
    rows = [_project(row, company_id, kind) for row in raw]
    if len({row["reference"] for row in rows}) != len(rows):
        raise ConfigurationError("Duplicate accounting identity.")
    with local_operation(actor=actor, operation=operation, resource="portfolio") as auth:
        if auth.owner_epoch != owner_epoch or str(OwnerState.objects.get(pk=1).context_namespace) != namespace:
            raise ConfigurationError("Owner context changed during provider read.")
        result = dict(version=1, provider="odoo", company_id=company_id, kind=kind, limit=limit,
                      started_at=started, observed_at=int(timezone.now().timestamp()),
                      rows=rows, source_read_succeeded=True, completeness_verified=False,
                      outstanding_payables_cents=None, settled_unspent_cash_cents=None,
                      spending_authorized=False)
        return {**result, "digest": digest(result)}
