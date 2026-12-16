"""Owner-local read-only projection of real ContaDigital invoice metadata."""
import json
import subprocess
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.energy.purchases import _positive
from apps.governance.models import OwnerState
from apps.governance.services import authorize, local_operation

EXECUTABLE = "/usr/local/bin/contadigital"
LIMIT = 20
MAX_OUTPUT = 512 * 1024


def _date(value):
    try:
        date = datetime.strptime(value, "%d-%m-%Y").date()
        if date.strftime("%d-%m-%Y") == value:
            return date
    except (ValueError, TypeError):
        pass
    raise ConfigurationError("Exact dd-MM-yyyy dates required.")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigurationError("Duplicate provider field.")
        result[key] = value
    return result


def _fetch(company_id, start, end, direction, limit):
    argv = [EXECUTABLE, "search", "--company-id", str(company_id),
            "--from", start, "--to", end, "--type", direction, "--limit", str(limit)]
    try:
        response = subprocess.run(argv, capture_output=True, check=True, timeout=30)
        if len(response.stdout) > MAX_OUTPUT:
            raise ConfigurationError("Invoice metadata exceeds response budget.")
        return json.loads(response.stdout, parse_float=Decimal, object_pairs_hook=_unique)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ConfigurationError("ContaDigital invoice evidence unavailable.") from exc


def _project(row, company_id):
    if type(row) is not dict or type(row.get("IdEmpresa")) is not int or row["IdEmpresa"] != company_id:
        raise ConfigurationError("Invoice company identity differs.")
    invoice_id = row.get("Id")
    _positive(invoice_id, 2**53-1)
    try:
        uuid = str(UUID(row["UUID"]))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Invalid invoice identity.") from exc
    currency = "MXN" if row.get("Moneda") in ("PESOS", "MXN") else None
    gross = None
    if currency == "MXN":
        try:
            value = row["Total"]
            if type(value) not in (Decimal, int, str):
                raise ValueError()
            amount = Decimal(value) * 100
            if not amount.is_finite() or not 0 <= amount <= 10**12-1 or amount != amount.to_integral_value():
                raise ValueError()
            gross = int(amount)
        except (KeyError, InvalidOperation, ValueError) as exc:
            raise ConfigurationError("Invalid exact MXN invoice amount.") from exc
    status = {"TIMBRADA": "stamped", "CANCELADA": "cancelled"}.get(str(row.get("Estatus")), "unknown")
    kind = {"ingreso": "income", "egreso": "credit_note", "pago": "payment"}.get(
        str(row.get("TipoComprobante")).lower(), "unknown")
    return dict(reference="contadigital:" + digest({"company_id": company_id, "uuid": uuid}),
                invoice_id=invoice_id, currency=currency, gross_cents=gross, status=status,
                document_kind=kind, unpaid_cents=None)


def read(*, actor, owner_epoch, company_id, start, end, direction, limit):
    _positive(company_id, 2**53-1)
    _positive(owner_epoch, 2**53-1)
    _positive(limit, LIMIT)
    if direction not in ("E", "R") or not 0 <= (_date(end) - _date(start)).days <= 31:
        raise ConfigurationError("Bounded invoice direction and date range required.")
    operation = "portfolio.invoice_evidence.read"
    auth = authorize(actor=actor, operation=operation, resource="portfolio")
    if auth.owner_epoch != owner_epoch:
        raise ConfigurationError("Owner epoch changed.")
    namespace = str(OwnerState.objects.get(pk=1).context_namespace)
    raw = _fetch(company_id, start, end, direction, limit)
    with local_operation(actor=actor, operation=operation, resource="portfolio") as auth:
        if auth.owner_epoch != owner_epoch or str(OwnerState.objects.get(pk=1).context_namespace) != namespace:
            raise ConfigurationError("Owner context changed during provider read.")
        if type(raw) is not list or len(raw) > limit:
            raise ConfigurationError("Invalid bounded invoice response.")
        rows = [_project(row, company_id) for row in raw]
        if len({row["reference"] for row in rows}) != len(rows) or len({row["invoice_id"] for row in rows}) != len(rows):
            raise ConfigurationError("Duplicate invoice identity.")
        result = dict(version=1, provider="contadigital", company_id=company_id,
                      start=start, end=end, direction=direction, limit=limit,
                      observed_at=int(timezone.now().timestamp()), invoices=rows,
                      source_read_succeeded=True, completeness_verified=False,
                      unpaid_balance_verified=False, spending_authorized=False)
        return {**result, "digest": digest(result)}
