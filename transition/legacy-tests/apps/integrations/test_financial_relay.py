from copy import deepcopy

import pytest
from django.utils import timezone

from apps.configuration.codec import canonical_json, digest
from apps.governance.models import GovernanceEvent
from apps.governance.services import bootstrap_owner, link_account, revoke_account
from apps.integrations.drive_provider import DriveProvider
from tests.apps.integrations.test_context import _initialize

pytestmark = pytest.mark.django_db
NAME = "arthexis_financial_evidence_review"
PRINCIPAL = "a" * 24
RID = "b" * 32


def seal(document):
    out = {k: v for k, v in document.items() if k != "digest"}
    return {**out, "digest": digest(out)}


@pytest.fixture
def owner(django_user_model):
    actor = django_user_model.objects.create_superuser(username="finance-review")
    bootstrap_owner(actor=actor)
    return actor


def invoice_document():
    return seal(dict(version=1, provider="contadigital", company_id=7072, limit=1,
        observed_at=int(timezone.now().timestamp()), source_read_succeeded=True,
        completeness_verified=False, spending_authorized=False, start="01-11-2026",
        end="30-11-2026", direction="E", unpaid_balance_verified=False, invoices=[
            dict(reference="contadigital:" + "c"*64, invoice_id=7, currency="MXN",
                 gross_cents=2500, status="stamped", document_kind="income", unpaid_cents=None)]))


def rpc(document, principal=PRINCIPAL, scope="read"):
    provider = DriveProvider(principal, scope)
    _initialize(provider)
    return provider.handle(dict(jsonrpc="2.0", id=2, method="tools/call",
        params=dict(name=NAME, arguments=dict(source_request_id=RID, document_json=canonical_json(document)))))


def test_relay_owner_and_audit(owner):
    document = invoice_document()
    assert rpc(document)["error"]["code"] == -32001
    account = link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    assert rpc(document, principal="d"*24)["error"]["code"] == -32001
    assert rpc(document, principal=None)["error"]["code"] == -32001
    result = rpc(document)["result"]["structuredContent"]
    assert result["source_digest"] == document["digest"]
    assert result["record_count"] == 1 and result["provenance"] == "owner_relayed"
    assert result["origin_verified"] is result["spending_authorized"] is False
    assert result["settled_unspent_cash_cents"] is result["outstanding_payables_cents"] is None
    assert result["digest"] == digest({k: v for k, v in result.items() if k != "digest"})
    assert GovernanceEvent.objects.filter(operation="portfolio.financial_relay.review",
        resource="financial:gway-001:" + RID + ":" + document["digest"]).count() == 1
    revoke_account(actor=owner, account_id=account.pk, expected_version=1)
    assert rpc(document)["error"]["code"] == -32001


def test_source_integrity_and_flags(owner):
    link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    document = invoice_document()
    changed = deepcopy(document)
    changed["invoices"][0]["gross_cents"] += 1
    assert rpc(changed)["error"]["code"] == -32602
    for key, value in (("spending_authorized", True), ("completeness_verified", True),
                       ("limit", 6), ("observed_at", document["observed_at"]-301)):
        assert rpc(seal({**document, key: value}))["error"]["code"] == -32602
    changed = deepcopy(document)
    changed["invoices"][0]["unpaid_cents"] = 0
    assert rpc(seal(changed))["error"]["code"] == -32602
    assert not GovernanceEvent.objects.filter(operation="portfolio.financial_relay.review").exists()


def test_accounting_document(owner):
    link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    now = int(timezone.now().timestamp())
    document = seal(dict(version=1, provider="odoo", company_id=1, limit=2, observed_at=now,
        started_at=now-1, source_read_succeeded=True, completeness_verified=False,
        spending_authorized=False, kind="liquidity", rows=[], outstanding_payables_cents=None,
        settled_unspent_cash_cents=None))
    result = rpc(document)["result"]["structuredContent"]
    assert result["record_count"] == 0 and result["settled_unspent_cash_cents"] is None
    assert rpc(seal({**document, "settled_unspent_cash_cents": 0}))["error"]["code"] == -32602


def test_gateway_receipt_requires_execute_and_internal_document(owner):
    link_account(actor=owner, provider="gway-remote", subject=PRINCIPAL)
    name = "arthexis_financial_evidence_verify"
    document = invoice_document()
    def invoke(scope, args, principal=PRINCIPAL):
        provider = DriveProvider(principal, scope)
        _initialize(provider)
        return provider.handle(dict(jsonrpc="2.0", id=2, method="tools/call",
                                    params=dict(name=name, arguments=args)))
    args = dict(source_request_id=RID, document_json=canonical_json(document))
    assert invoke("read", args)["error"]["code"] == -32001
    assert invoke("execute", args, "d"*24)["error"]["code"] == -32001
    assert invoke("execute", dict(source_request_id=RID))["error"]["code"] == -32602
    result = invoke("execute", args)["result"]["structuredContent"]
    assert result["origin_verified"] and result["provenance"] == "gateway_owned_receipt"
    assert not result["spending_authorized"] and not result["completeness_verified"]
    assert result["settled_unspent_cash_cents"] is None
    assert GovernanceEvent.objects.filter(operation="portfolio.financial_relay.verify",
        resource="financial:gway-001:" + RID + ":" + document["digest"]).count() == 1
    assert rpc(document)["result"]["structuredContent"]["origin_verified"] is False
