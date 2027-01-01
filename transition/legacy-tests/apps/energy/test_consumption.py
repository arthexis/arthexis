import hashlib
import hmac
import json
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.energy import consumption
from apps.energy.models import CustomerAccount, EnergyConsumptionReceipt, LedgerEntry
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, bootstrap_owner

pytestmark = pytest.mark.django_db
REPORT_KEY = b"report-fixture-" * 3
ATTR_KEY = b"attribution-fixture-" * 3


def sign(document, domain, key):
    message = ("arthexis.consumption.fixture." + domain + ".v1\n" + canonical_json(document)).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def bind(args):
    args["report_signature"] = sign(args["report"], "report", REPORT_KEY)
    args["attribution"]["report_digest"] = digest(args["report"])
    args["attribution_signature"] = sign(args["attribution"], "attribution", ATTR_KEY)
    return args


@pytest.fixture
def evidence(django_user_model):
    owner = django_user_model.objects.create_superuser(username="consumption-owner")
    bootstrap_owner(actor=owner)
    account = CustomerAccount.objects.create(key="customer-fixture", name="Customer")
    now = int(timezone.now().timestamp())
    return bind(dict(actor=owner, command_id=uuid4(),
        report=dict(source="reports-fixture", session_ref="a"*64, revision="b"*64,
                    status="finalized", energy_units=125000, ended_at=now-60, observed_at=now),
        attribution=dict(authority="commerce-fixture", account_id=account.pk, account_key=account.key,
                         namespace=str(OwnerState.objects.get().context_namespace), observed_at=now)))


@pytest.fixture
def enabled(settings):
    settings.ENERGY_CONSUMPTION_FIXTURE_ENABLED = True
    settings.ENERGY_REPORTS_FIXTURE_KEYS = {"reports-fixture": REPORT_KEY}
    settings.ENERGY_ATTRIBUTION_FIXTURE_KEYS = {"commerce-fixture": ATTR_KEY}


def test_record_and_replay(evidence, enabled):
    result = consumption.record(**evidence)
    assert result["report"]["energy_units"] == 125000
    assert result["allocation_status"] == "unresolved"
    assert not result["credit_mutation_authorized"]
    assert not result["provider_verified"]
    assert consumption.record(**evidence) == result
    assert consumption.inspect(actor=evidence["actor"], receipt_id=result["receipt_id"]) == result
    with pytest.raises(GovernanceConflict, match="already recorded"):
        consumption.record(**{**evidence, "command_id": uuid4()})
    changed = {**evidence, "report": {**evidence["report"], "revision": "c"*64},
               "attribution": dict(evidence["attribution"])}
    with pytest.raises(GovernanceConflict):
        consumption.record(**bind(changed))
    assert EnergyConsumptionReceipt.objects.count() == 1
    assert not LedgerEntry.objects.exists()
    assert CustomerAccount.objects.get().balance_kwh == 0


def test_disabled(evidence):
    with pytest.raises(ConfigurationError, match="disabled"):
        consumption.record(**evidence)
    assert not EnergyConsumptionReceipt.objects.exists()


def test_invalid_evidence(evidence, enabled, django_user_model):

    for field, value in (("status", "active"), ("energy_units", None),
                         ("energy_units", True), ("session_ref", "raw-id"),
                         ("observed_at", evidence["report"]["observed_at"]-360)):
        args = {**evidence, "report": {**evidence["report"], field: value},
                "attribution": dict(evidence["attribution"])}
        with pytest.raises(ConfigurationError):
            consumption.record(**bind(args))
    for field, value in (("namespace", str(uuid4())), ("account_key", "wrong-key")):
        args = {**evidence, "report": dict(evidence["report"]),
                "attribution": {**evidence["attribution"], field: value}}
        with pytest.raises((ConfigurationError, GovernanceConflict)):
            consumption.record(**bind(args))
    with pytest.raises(ConfigurationError, match="authentication failed"):
        consumption.record(**{**evidence, "report_signature": "c"*64})
    with pytest.raises(ConfigurationError, match="authentication failed"):
        consumption.record(**{**evidence, "attribution_signature": "c"*64})
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        consumption.record(**{**evidence, "actor": other})
    with override_settings(ENERGY_ATTRIBUTION_FIXTURE_KEYS={"commerce-fixture": REPORT_KEY}):
        with pytest.raises(ConfigurationError, match="Distinct"):
            consumption.record(**evidence)
    assert not EnergyConsumptionReceipt.objects.exists()


def test_adapter_parity(evidence, enabled):
    from apps.integrations.product_fixture import EnergyFixtureProvider
    from apps.integrations.provider import FixturePrincipal
    from tests.apps.integrations.test_context import _initialize, _rpc

    owner = evidence["actor"]
    state = OwnerState.objects.get(pk=1)
    fixture = EnergyFixtureProvider(FixturePrincipal(owner.pk, state.epoch, state.context_namespace))
    _initialize(fixture)
    args = {k: v for k, v in evidence.items() if k != "actor"}
    args["command_id"] = str(args["command_id"])
    name = "arthexis_energy_consumption_record"
    def rpc(name, arguments):
        return _rpc(fixture, "tools/call", {"name": name, "arguments": arguments})
    assert rpc(name, args)["error"]["code"] == -32001
    client = Client()
    client.force_login(owner)
    url = reverse("admin:energy_energypurchasereceipt_operations")
    form = {"operation": name, "arguments": json.dumps(args)}
    preview = client.post(url, form)
    confirmed = client.post(url, {**form, "confirm": "on", "approve_only": "on",
                                   "approval_digest": preview.context["form"].initial["approval_digest"]})
    approval_id = json.loads(confirmed.context["result"])["approval_id"]
    assert not EnergyConsumptionReceipt.objects.exists()
    result = rpc(name, {**args, "approval_id": approval_id})["result"]["structuredContent"]
    read = "arthexis_energy_consumption_inspect"
    read_args = {"receipt_id": result["receipt_id"]}
    assert rpc(read, read_args)["result"]["structuredContent"] == result
    manual = client.post(url, {"operation": read, "arguments": json.dumps(read_args)})
    assert json.loads(manual.context["result"]) == result


def test_zero_energy_and_recovery_fence(evidence, enabled):
    from apps.recovery.generation_energy import verify_energy

    args = {**evidence, "report": {**evidence["report"], "energy_units": 0},
            "attribution": dict(evidence["attribution"])}
    result = consumption.record(**bind(args))
    assert result["report"]["energy_units"] == 0
    assert not LedgerEntry.objects.exists()
    with pytest.raises(ConfigurationError, match="consumption-aware"):
        verify_energy({})


def test_archival_consumption_evidence(evidence, enabled):
    from copy import deepcopy
    from arthexis.reconciliation.generation_consumption import TABLE, validate

    consumption.record(**evidence)
    row = EnergyConsumptionReceipt.objects.get()
    origin = evidence["attribution"]["namespace"]
    item = dict(table=TABLE, id=row.pk, data=dict(
        session_key=row.session_key, command_id=str(row.command_id), account_id=row.account_id,
        actor_id=row.actor_id, owner_epoch=row.owner_epoch, document=row.document,
        digest=row.digest, created_at=row.created_at.isoformat(), origin_namespace=origin))
    rows = dict(auxiliary={1: item}, account={row.account_id: {"key": row.account.key}})
    validate(rows, namespace=origin)
    for mutation in ("duplicate", "amount", "account", "foreign"):
        bad = deepcopy(rows)
        if mutation == "duplicate":
            bad["auxiliary"][2] = deepcopy(item)
        elif mutation == "amount":
            bad["auxiliary"][1]["data"]["document"]["report"]["energy_units"] = 2
        elif mutation == "account":
            bad["account"][row.account_id]["key"] = "wrong"
        else:
            bad["auxiliary"][1]["data"]["origin_namespace"] = str(uuid4())
        with pytest.raises(ConfigurationError):
            validate(bad, namespace=origin)
