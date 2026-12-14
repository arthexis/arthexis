"""Owner-relayed source receipts: integrity, not independent origin attestation."""
import re

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.governance.services import local_operation
from apps.governance.models import OwnerState

from .invoice_evidence import _date

MAX_ROWS = 5
MAX_DOCUMENT = 2800
MAX_CENTS = 10**12 - 1
COMMON = {"version", "provider", "company_id", "limit", "observed_at",
          "source_read_succeeded", "completeness_verified", "spending_authorized", "digest"}


def require(condition):
    if not condition:
        raise ConfigurationError("Invalid financial source observation.")


def integer(value, minimum=1, maximum=2**53-1):
    return type(value) is int and minimum <= value <= maximum


def identifier(value, prefix="", size=64):
    return type(value) is str and re.fullmatch(re.escape(prefix) + rf"[0-9a-f]{{{size}}}", value) is not None


def _validate_row(row, provider, kind):
    require(type(row) is dict)
    if provider == "contadigital":
        require(set(row) == {"reference", "invoice_id", "currency", "gross_cents",
                             "status", "document_kind", "unpaid_cents"})
        require(integer(row["invoice_id"]) and row["status"] in ("stamped", "cancelled", "unknown")
                and row["document_kind"] in ("income", "credit_note", "payment", "unknown")
                and row["unpaid_cents"] is None)
        field, minimum = "gross_cents", 0
    elif kind == "payables":
        require(set(row) == {"reference", "currency", "residual_cents", "direction", "payment_state"})
        require(row["direction"] in ("credit", "payable") and row["payment_state"] in
                ("not_paid", "partial", "in_payment", "paid", "reversed", "unknown"))
        field, minimum = "residual_cents", 1
    else:
        require(set(row) == {"reference", "account_reference", "currency", "ledger_balance_cents"})
        require(identifier(row["account_reference"], "odoo:"))
        field, minimum = "ledger_balance_cents", -MAX_CENTS
    require(identifier(row["reference"], provider + ":"))
    require((row["currency"] is None and row[field] is None) or
            (row["currency"] == "MXN" and integer(row[field], minimum, MAX_CENTS)))


def validate(document, now):
    require(type(document) is dict)
    provider = document.get("provider")
    if provider == "contadigital":
        require(set(document) == COMMON | {"start", "end", "direction", "invoices", "unpaid_balance_verified"})
        require(document["direction"] in ("E", "R") and
                0 <= (_date(document["end"]) - _date(document["start"])).days <= 31 and
                document["unpaid_balance_verified"] is False)
        rows, kind = document["invoices"], document["direction"]
    else:
        require(provider == "odoo" and set(document) == COMMON | {"kind", "started_at", "rows",
                "outstanding_payables_cents", "settled_unspent_cash_cents"})
        require(document["kind"] in ("payables", "liquidity") and
                document["outstanding_payables_cents"] is None and
                document["settled_unspent_cash_cents"] is None and
                integer(document["started_at"]) and integer(document["observed_at"]) and
                document["started_at"] <= document["observed_at"])
        rows, kind = document["rows"], document["kind"]
    require(type(document["version"]) is int and document["version"] == 1
            and integer(document["company_id"]) and integer(document["limit"], 1, MAX_ROWS)
            and integer(document["observed_at"], now-300, now+30)
            and document["source_read_succeeded"] is True
            and document["completeness_verified"] is False and document["spending_authorized"] is False
            and type(rows) is list and len(rows) <= document["limit"])
    for row in rows:
        _validate_row(row, provider, kind)
    require(len({row["reference"] for row in rows}) == len(rows))
    if provider == "contadigital":
        require(len({row["invoice_id"] for row in rows}) == len(rows))
    require(identifier(document["digest"]) and document["digest"] ==
            digest({k: v for k, v in document.items() if k != "digest"}))
    return kind, rows


def review(*, actor, source_request_id, document_json):
    """Audit an owner-supplied bounded observation, never certify the receipt."""
    return _review(actor=actor, source_request_id=source_request_id, document_json=document_json, verified=False)


def verify_gateway_receipt(*, actor, source_request_id, document_json):
    """Private receiver only: the trusted gateway has resolved an owned receipt."""
    return _review(actor=actor, source_request_id=source_request_id, document_json=document_json, verified=True)


def _review(*, actor, source_request_id, document_json, verified):
    require(identifier(source_request_id, size=32) and type(document_json) is str
            and document_json.isascii() and len(document_json) <= MAX_DOCUMENT)
    document = loads(document_json)
    require(canonical_json(document) == document_json)
    kind, rows = validate(document, int(timezone.now().timestamp()))
    resource = "financial:gway-001:" + source_request_id + ":" + document["digest"]
    operation = "portfolio.financial_relay.verify" if verified else "portfolio.financial_relay.review"
    with local_operation(actor=actor, operation=operation, resource=resource) as auth:
        result = dict(version=1, provenance="gateway_owned_receipt" if verified else "owner_relayed", claimed_source_node="gway-001",
                      source_request_id=source_request_id, source_digest=document["digest"],
                      owner_epoch=auth.owner_epoch,
                      owner_namespace=str(OwnerState.objects.get(pk=1).context_namespace),
                      provider=document["provider"], company_id=document["company_id"], kind=kind,
                      observed_at=document["observed_at"], record_count=len(rows),
                      origin_verified=verified, completeness_verified=False,
                      outstanding_payables_cents=None, settled_unspent_cash_cents=None,
                      spending_authorized=False)
        return {**result, "digest": digest(result)}
