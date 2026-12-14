"""Authenticated fixture funding evidence; no live bank or invoice authority."""
import hashlib
import hmac

from django.conf import settings
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.models import OwnerState
from apps.governance.services import local_operation

from . import portfolio_energy_funding as funding
from . import portfolio_sustainability as sustainability

FIELDS = ("provider", "pool", "reference", "namespace", "snapshot_digest",
          "payload_digest", "currency", "as_of", "observed_at")


def _authenticate(role, statement, signature, payload, scope, now):
    if type(statement) is not dict or set(statement) != set(FIELDS):
        raise ConfigurationError("Exact financial evidence statement required.")
    for field in ("provider", "pool", "reference"):
        if type(statement[field]) is not str or not sustainability.REF.fullmatch(statement[field]):
            raise ConfigurationError("Invalid financial evidence identity.")
    if (statement["namespace"] != scope["namespace"]
            or statement["snapshot_digest"] != scope["snapshot_digest"]
            or statement["currency"] != "MXN" or statement["payload_digest"] != digest(payload)):
        raise ConfigurationError("Financial evidence does not bind this scenario.")
    as_of, observed = statement["as_of"], statement["observed_at"]
    if (type(as_of) is not int or type(observed) is not int
            or not now - 300 <= as_of <= observed <= now + 30):
        raise ConfigurationError("Financial evidence is stale or has inconsistent times.")
    key = getattr(settings, "PORTFOLIO_FINANCIAL_FIXTURE_KEYS", {}).get(
        (role, statement["provider"], statement["pool"]))
    if (type(key) is not bytes or len(key) < 32 or type(signature) is not str
            or len(signature) != 64 or not signature.isascii()):
        raise ConfigurationError("Trusted financial fixture key required.")
    message = ("arthexis.financial.fixture." + role + ".v1\n" + canonical_json(statement)).encode()
    if not hmac.compare_digest(hmac.new(key, message, hashlib.sha256).hexdigest(), signature):
        raise ConfigurationError("Financial evidence authentication failed.")
    return key


def preview(*, actor, snapshot_id, account_costs, cash, infrastructure, cash_statement,
            cash_signature, cost_statement, cost_signature):
    if getattr(settings, "PORTFOLIO_FINANCIAL_FIXTURE_ENABLED", False) is not True:
        raise ConfigurationError("Financial evidence fixture is disabled.")
    with local_operation(actor=actor, operation="portfolio.financial_evidence.preview", resource="portfolio"):
        result = funding.preview(actor=actor, snapshot_id=snapshot_id, account_costs=account_costs,
                                 cash=cash, infrastructure=infrastructure)
        scope = {"namespace": str(OwnerState.objects.get().context_namespace),
                 "snapshot_digest": result["snapshot_digest"]}
        now = int(timezone.now().timestamp())
        cash_key = _authenticate("cash", cash_statement, cash_signature, cash, scope, now)
        cost_payload = {"account_costs": account_costs, "infrastructure": infrastructure,
                        "allocations": [{"account_id": line["account_id"],
                                         "digest": line["allocation_digest"]}
                                        for line in result["account_costs"]]}
        cost_key = _authenticate("cost", cost_statement, cost_signature, cost_payload, scope, now)
        if (cash_key == cost_key or cash_statement["pool"] != cost_statement["pool"]
                or cash_statement["as_of"] != cost_statement["as_of"]):
            raise ConfigurationError("Distinct authorities and common cash pool/cutoff required.")
        refs = [line["cost_reference"] for line in account_costs] + [line["reference"] for line in infrastructure]
        if len(set(refs)) != len(refs):
            raise ConfigurationError("Supply and infrastructure obligations must be disjoint.")
        out = {**result, "funding_digest": result["digest"], "cash_statement": dict(cash_statement),
               "cost_statement": dict(cost_statement), "fixture_signatures_verified": True}
        out.pop("digest")
        return {**out, "digest": digest(out)}
