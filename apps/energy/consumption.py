"""Dual-authority commercial consumption evidence, fixture-only."""
import hashlib
import hmac
from uuid import UUID

from django.conf import settings
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, local_operation

from . import purchases
from .models import CustomerAccount, EnergyConsumptionReceipt

REPORT_FIELDS = ("source", "session_ref", "revision", "status", "energy_units",
                 "ended_at", "observed_at")
ATTRIBUTION_FIELDS = ("authority", "report_digest", "account_id", "account_key",
                      "namespace", "observed_at")


def _hash(value):
    return type(value) is str and purchases.HASH.fullmatch(value) is not None


def _identity(value):
    return type(value) is str and purchases.IDENTITY.fullmatch(value) is not None


def _authenticate(document, signature, fields, domain, key, now):
    if (type(document) is not dict or set(document) != set(fields)
            or not _hash(signature) or type(key) is not bytes or len(key) < 32):
        raise ConfigurationError("Exact trusted consumption evidence required.")
    message = ("arthexis.consumption.fixture." + domain + ".v1\n" + canonical_json(document)).encode()
    expected = hmac.new(key, message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ConfigurationError("Consumption evidence authentication failed.")
    stamp = document["observed_at"]
    if type(stamp) is not int or not now - 300 <= stamp <= now + 30:
        raise ConfigurationError("Consumption evidence is outside the freshness window.")


def _verify(report, report_signature, attribution, attribution_signature, namespace):
    if getattr(settings, "ENERGY_CONSUMPTION_FIXTURE_ENABLED", False) is not True:
        raise ConfigurationError("Consumption fixture is disabled.")
    if (type(report) is not dict or not _identity(report.get("source"))
            or type(attribution) is not dict or not _identity(attribution.get("authority"))):
        raise ConfigurationError("Missing evidence authority.")
    report_key = getattr(settings, "ENERGY_REPORTS_FIXTURE_KEYS", {}).get(report["source"])
    attribution_key = getattr(settings, "ENERGY_ATTRIBUTION_FIXTURE_KEYS", {}).get(attribution["authority"])
    if report_key == attribution_key:
        raise ConfigurationError("Distinct reporting and attribution authorities required.")
    now = int(timezone.now().timestamp())
    _authenticate(report, report_signature, REPORT_FIELDS, "report", report_key, now)
    _authenticate(attribution, attribution_signature, ATTRIBUTION_FIELDS, "attribution", attribution_key, now)
    if (report["status"] != "finalized" or not _hash(report["session_ref"])
            or not _hash(report["revision"]) or type(report["energy_units"]) is not int
            or not 0 <= report["energy_units"] <= purchases.MAX_UNITS
            or type(report["ended_at"]) is not int or not 0 < report["ended_at"] <= report["observed_at"]
            or attribution["report_digest"] != digest(report)
            or attribution["namespace"] != namespace
            or not _identity(attribution["account_key"])):
        raise ConfigurationError("Unfinalized or unbound consumption evidence.")
    purchases._positive(attribution["account_id"], 2**53-1)
    return digest({"source": report["source"], "session_ref": report["session_ref"]})


def _view(row):
    doc = row.document
    report, attribution = doc["report"], doc["attribution"]
    if (digest(doc) != row.digest or attribution["account_id"] != row.account_id
            or attribution["report_digest"] != digest(report)
            or row.session_key != digest({"source": report["source"], "session_ref": report["session_ref"]})):
        raise GovernanceConflict("Consumption receipt evidence differs.")
    return {"receipt_id": row.pk, "digest": row.digest, "owner_epoch": row.owner_epoch, **doc}


def record(*, actor, command_id, report, report_signature, attribution, attribution_signature):
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact consumption command UUID required.")
    with local_operation(actor=actor, operation="energy.consumption.record", resource="energy") as auth:
        namespace = str(OwnerState.objects.get().context_namespace)
        key = _verify(report, report_signature, attribution, attribution_signature, namespace)
        doc = {"version": 1, "report": dict(report), "attribution": dict(attribution),
               "verification": "dual_fixture_authenticated", "provider_verified": False,
               "allocation_status": "unresolved", "credit_mutation_authorized": False}
        prior = EnergyConsumptionReceipt.objects.filter(command_id=command_id).first()
        if prior:
            if prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch or prior.digest != digest(doc):
                raise GovernanceConflict("Consumption command conflicts.")
            return _view(prior)
        from apps.recovery.models import HistoricalReference

        if (EnergyConsumptionReceipt.objects.filter(session_key=key).exists()
                or HistoricalReference.objects.filter(kind="auxiliary",
                    document__table="energy_energyconsumptionreceipt", document__data__session_key=key).exists()):
            raise GovernanceConflict("Session already recorded; reconcile the existing evidence.")
        account = CustomerAccount.objects.filter(pk=attribution["account_id"], key=attribution["account_key"],
                                                 active=True).first()
        if account is None:
            raise GovernanceConflict("Commercial account missing or inactive.")
        row = EnergyConsumptionReceipt.objects.create(session_key=key, command_id=command_id, account=account,
                    actor_id=auth.actor_id, owner_epoch=auth.owner_epoch, document=doc, digest=digest(doc))
        return _view(row)


def inspect(*, actor, receipt_id):
    purchases._positive(receipt_id, 2**53-1)
    with local_operation(actor=actor, operation="energy.consumption.inspect", resource="energy"):
        row = EnergyConsumptionReceipt.objects.filter(pk=receipt_id).first()
        if row is None:
            raise ConfigurationError("Unknown consumption receipt.")
        return _view(row)
