"""Transport-neutral product contracts; integration must bind a verified principal."""

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from apps.configuration.codec import ConfigurationError, canonical_json

from . import products, releases, release_support, strategy, strategic_links, dependency_graph, dependency_extract, portfolio, portfolio_census, portfolio_candidates, portfolio_effort, portfolio_scope, feedback
from . import portfolio_sustainability, portfolio_energy_funding, portfolio_financial_evidence
from apps.energy import purchases, payment_evidence, reversals, consumption, allocation
from .product_results import RESULTS

ID = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}
CURSOR = {**ID, "minimum": 0}
LIMIT = {**ID, "maximum": 100}
KEY = {"type": "string", "maxLength": 80}
COMMAND = {"type": "string", "format": "uuid", "maxLength": 36}
NULL_ID = {"type": ["integer", "null"], "minimum": 1, "maximum": 2**53 - 1}


def _object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


COMPONENT = _object({"key": KEY, "repository_id": ID,
                     "role": {"type": "string", "enum": list(products.COMPONENT_ROLES)},
                     "purpose": {"type": "string", "maxLength": 240}})
COMPONENT["required"] = ["key", "repository_id"]


def _installation_link(**kwargs):
    return {"installation_id": releases.link_installation(**kwargs)}


@dataclass(frozen=True)
class ProductOperation:
    name: str
    permission: str
    properties: dict
    handler: object
    write: bool = False
    optional: tuple = ()

    def input_schema(self):
        from copy import deepcopy

        schema = _object(deepcopy(self.properties))
        schema["required"] = [key for key in self.properties if key not in self.optional]
        return schema

    def declaration(self):
        from copy import deepcopy

        return {"id": self.name, "permission": self.permission,
                "input_schema": self.input_schema(),
                "result_schema": deepcopy(RESULTS[self.name]),
                "effect": "local_write" if self.write else "read_with_local_audit",
                "principal": "verified_current_owner",
                "manual_path": ("admin:demand_strategicitem_operations" if self.name.startswith("arthexis_strategy_")
                                else "admin:demand_dependencysnapshot_operations" if self.name.startswith("arthexis_dependency_")
                                else "admin:demand_portfoliocensuspage_operations" if self.name.startswith("arthexis_portfolio_census_") or self.name.startswith("arthexis_portfolio_partition_")
                                else "admin:demand_portfoliopolicy_operations" if self.name.startswith("arthexis_portfolio_scope_")
                                else "admin:demand_portfoliosnapshot_operations" if self.name.startswith("arthexis_portfolio_")
                                else "admin:demand_feedbackcohort_operations" if self.name.startswith("arthexis_feedback_")
                                else "admin:energy_energypurchasereceipt_operations" if self.name.startswith("arthexis_energy_")
                                else "admin:demand_product_operations"),
                "receipt_policy": "exact_command_uuid_digest_epoch" if self.write else "local_audit",
                "availability": "local_adapter_unregistered_mcp"}


OPERATIONS = (
    ProductOperation("arthexis_product_list", "product.list",
                     {"after_id": CURSOR, "limit": LIMIT}, products.list_products),
    ProductOperation("arthexis_product_describe", "product.describe",
                     {"key": KEY, "revision": NULL_ID}, products.describe),
    ProductOperation("arthexis_product_revise", "product.revise",
                     {"key": KEY, "expected_revision": {**CURSOR, "maximum": 2**31 - 2},
                      "command_id": COMMAND, "name": {"type": "string", "maxLength": 160},
                      "lifecycle": {"type": "string", "enum": ["planned", "active", "maintenance", "retired"]},
                      "components": {"type": "array", "maxItems": 200, "items": COMPONENT},
                      "metadata": {"type": "object"}, "metadata_schema_id": NULL_ID}, products.revise, True),
    ProductOperation("arthexis_release_list", "product.release.list",
                     {"key": KEY, "after_id": CURSOR, "limit": LIMIT}, releases.list_releases),
    ProductOperation("arthexis_release_describe", "product.release.describe",
                     {"release_id": ID}, releases.describe),
    ProductOperation("arthexis_release_declare", "product.release.declare",
                     {"key": KEY, "expected_revision": ID, "version": KEY, "command_id": COMMAND,
                      "artifacts": {"type": "array", "minItems": 1, "maxItems": 200, "items": _object({
                          "component": KEY, "key": KEY, "sha256": {"type": "string", "maxLength": 64},
                          "source_revision": {"type": "string", "maxLength": 40},
                          "package_decision_id": ID, "pull_observation_id": ID})}}, releases.declare, True),
    ProductOperation("arthexis_installation_list", "product.installation.list",
                     {"release_id": ID, "after_id": CURSOR, "limit": LIMIT}, releases.list_installations),
    ProductOperation("arthexis_installation_link", "product.installation.link",
                     {"artifact_id": ID, "plan_id": ID, "target": KEY, "command_id": COMMAND}, _installation_link, True),
    ProductOperation("arthexis_installation_describe", "product.installation.describe",
                     {"installation_id": ID}, releases.installation),
    ProductOperation("arthexis_artifact_lineage", "product.artifact.lineage",
                     {"artifact_id": ID, "after_issue_id": CURSOR, "limit": LIMIT}, releases.lineage),
    ProductOperation("arthexis_artifact_history", "product.artifact.history",
                     {"artifact_id": ID, "after_link_id": CURSOR, "limit": LIMIT}, releases.historical_lineage),
    ProductOperation("arthexis_installation_history", "product.installation.history",
                     {"installation_id": ID, "after_id": CURSOR, "limit": LIMIT}, releases.deployment_history),
    ProductOperation("arthexis_support_inspect", "product.support.inspect",
                     {"release_id": ID, "after_number": CURSOR, "limit": LIMIT}, release_support.inspect),
    ProductOperation("arthexis_support_revise", "product.support.revise",
                     {"release_id": ID, "expected_revision": {**CURSOR, "maximum": 2**31 - 2},
                      "status": {"type": "string", "enum": list(release_support.STATUSES)},
                      "reason": {"type": "string", "maxLength": 240}, "command_id": COMMAND}, release_support.revise, True),
)
STRATEGIC_KINDS = {"type": "string", "enum": list(strategy.PARENT_KIND)}
STRATEGIC_REF = {"key": KEY, "revision": ID}
STRATEGIC_LINK = _object({"kind": {"type": "string", "enum": list(strategic_links.TARGETS)}, "target_id": ID})
VERIFICATIONS = {"type": "array", "maxItems": 64, "items": _object({
    "criterion": {"type": "integer", "minimum": 0, "maximum": 63},
    "kind": {"type": "string", "enum": ["pull_observation", "simulation", "transition"]}, "evidence_id": ID,
    "check": {"type": "string", "maxLength": 100}, "reason": {"type": "string", "maxLength": 240},
})}
STRATEGIC_OPERATIONS = (
    ProductOperation("arthexis_strategy_list", "strategy.list",
                     {"after_id": CURSOR, "limit": LIMIT}, strategy.list_items),
    ProductOperation("arthexis_strategy_describe", "strategy.describe",
                     {"key": KEY, "revision": NULL_ID}, strategy.describe),
    ProductOperation("arthexis_strategy_revise", "strategy.revise", {
        "key": KEY, "kind": STRATEGIC_KINDS, "parent_id": NULL_ID,
        "expected_revision": {**CURSOR, "maximum": 2**31 - 2},
        "title": {"type": "string", "maxLength": 160}, "outcome": {"type": "string", "maxLength": 4000},
        "criteria": {"type": "array", "maxItems": 64, "items": {"type": "string", "maxLength": 500}},
        "constraints": {"type": "array", "maxItems": 64, "items": {"type": "string", "maxLength": 500}},
        "lifecycle": {"type": "string", "enum": list(strategy.LIFECYCLE)},
        "product_revision_ids": {"type": "array", "maxItems": 100, "items": ID},
        "metadata": {"type": "object"}, "metadata_schema_id": NULL_ID,
        "command_id": COMMAND}, strategy.revise, True),
    ProductOperation("arthexis_strategy_links_replace", "strategy.links.replace", {
        **STRATEGIC_REF, "expected_link_revision": {**CURSOR, "maximum": 2**31 - 2},
        "links": {"type": "array", "maxItems": 100, "items": STRATEGIC_LINK},
        "reason": {"type": "string", "maxLength": 240}, "command_id": COMMAND}, strategic_links.replace, True),
    ProductOperation("arthexis_strategy_links_inspect", "strategy.links.inspect",
                     {**STRATEGIC_REF, "link_revision": NULL_ID}, strategic_links.inspect),
    ProductOperation("arthexis_strategy_acceptance_preview", "strategy.acceptance.preview",
                     {**STRATEGIC_REF, "link_revision": ID, "verifications": VERIFICATIONS, "command_id": COMMAND},
                     strategic_links.acceptance_preview, optional=("command_id",)),
    ProductOperation("arthexis_strategy_accept", "strategy.acceptance.record",
                     {**STRATEGIC_REF, "link_revision": ID, "verifications": VERIFICATIONS,
                      "expected_digest": {"type": "string", "maxLength": 64}, "command_id": COMMAND},
                     strategic_links.accept, True),
    ProductOperation("arthexis_strategy_references", "strategy.references", {
        "kind": {"type": "string", "enum": list(strategic_links.TARGETS)}, "target_id": ID,
        "include_history": {"type": "boolean"}, "after_id": CURSOR, "limit": LIMIT}, strategic_links.references),
    ProductOperation("arthexis_strategy_acceptance_detail", "strategy.acceptance.detail",
                     {"acceptance_id": ID}, strategic_links.acceptance_detail),
    ProductOperation("arthexis_strategy_acceptance_history", "strategy.acceptance.history",
                     {**STRATEGIC_REF, "link_revision": ID, "after_id": CURSOR, "limit": {**LIMIT, "maximum": 20}}, strategic_links.acceptance_history),
    ProductOperation("arthexis_strategy_aggregate", "strategy.aggregate", {
        "kind": {"type": "string", "enum": list(strategic_links.TARGETS)},
        "item_ids": {"type": "array", "minItems": 1, "maxItems": 100, "items": ID},
        "after_id": CURSOR, "limit": LIMIT}, strategic_links.aggregate),
    ProductOperation("arthexis_strategy_delivery", "strategy.delivery.inspect",
                     {**STRATEGIC_REF, "link_revision": NULL_ID}, strategic_links.delivery),
)
GRAPH_KEY = {"type": "string", "maxLength": 100}
GRAPH_REF = {"snapshot_id": ID}
GRAPH_PAGE = {"offset": CURSOR, "limit": LIMIT}
GRAPH_COVERAGE = _object({"repository_id": ID,
    "status": {"type": "string", "enum": list(dependency_graph.COVERAGE)},
    "source_revision": {"type": ["string", "null"], "maxLength": 40},
    "observed_at": {"type": "string", "maxLength": 40}, "reason": {"type": "string", "maxLength": 240}})
GRAPH_EDGE = _object({"consumer": GRAPH_KEY, "supplier": GRAPH_KEY,
    "kind": {"type": "string", "enum": list(dependency_graph.KINDS[:-3])},
    "evidence": _object({"source": {"type": "string"}, "source_revision": {"type": ["string", "null"], "maxLength": 40},
        "version_constraint": {"type": "string", "maxLength": 240}, "scope": {"type": "string", "maxLength": 240},
        "observed_at": {"type": "string", "maxLength": 40}, "locator": {"type": "string", "maxLength": 240},
        "confidence": {"type": "string"}})})
GRAPH_INPUT = {"command_id": COMMAND, "freshness_days": {"type": "integer", "minimum": 1, "maximum": 365}, "coverage": {"type": "array", "maxItems": 3000, "items": GRAPH_COVERAGE},
               "edges": {"type": "array", "maxItems": 2000, "items": GRAPH_EDGE}}
DEPENDENCY_OPERATIONS = (
    ProductOperation("arthexis_dependency_list", "dependency.list", {"after_id": CURSOR, "limit": LIMIT}, dependency_graph.list_snapshots),
    ProductOperation("arthexis_dependency_capture", "dependency.capture", {**GRAPH_INPUT, "expected_number": CURSOR}, dependency_graph.capture, True),
    ProductOperation("arthexis_dependency_incremental", "dependency.incremental", {**GRAPH_INPUT, "base_snapshot_id": ID}, dependency_graph.incremental, True),
    ProductOperation("arthexis_dependency_inspect", "dependency.inspect", {**GRAPH_REF, "offset": CURSOR,
        "limit": {**LIMIT, "maximum": 30}, "section": {"type": "string", "enum": ["nodes", "edges", "coverage", "work"]}}, dependency_graph.inspect),
    ProductOperation("arthexis_dependency_impact", "dependency.confidence_impact", {**GRAPH_REF, **GRAPH_PAGE,
        "root": GRAPH_KEY, "direction": {"type": "string", "enum": ["upstream", "downstream"]}}, dependency_graph.confidence_impact),
    ProductOperation("arthexis_dependency_cycles", "dependency.cycles", {**GRAPH_REF, **GRAPH_PAGE}, dependency_graph.cycles),
    ProductOperation("arthexis_dependency_affected", "dependency.affected", {**GRAPH_REF, **GRAPH_PAGE, "root": GRAPH_KEY}, dependency_graph.affected),
    ProductOperation("arthexis_dependency_extract", "dependency.extract", {"repository_id": ID,
        "source_revision": {"type": "string", "maxLength": 40}, "observed_at": {"type": "string", "maxLength": 40},
        "module_map": {"type": "object"}, "files": {"type": "array", "maxItems": 12, "items": _object({"path": GRAPH_KEY, "content": {"type": "string", "maxLength": 16384}})}}, dependency_extract.extract),
)
PORTFOLIO_FACTOR = {"type": ["integer", "null"], "minimum": 0, "maximum": 100}
PORTFOLIO_AXIS = {"type": "string", "enum": list(portfolio.FACTORS)}
PORTFOLIO_PAGE = {"offset": CURSOR, "limit": {**LIMIT, "maximum": 30}}
PORTFOLIO_OPERATIONS = (
    ProductOperation("arthexis_portfolio_policy_revise", "portfolio.policy.revise", {
        "expected_number": CURSOR, "command_id": COMMAND,
        "document": _object({"weights": _object({key: {"type": "integer", "minimum": 0, "maximum": 100}
                                                  for key in portfolio.FACTORS}),
                             "x_axis": PORTFOLIO_AXIS, "y_axis": PORTFOLIO_AXIS})}, portfolio.revise_policy, True),
    ProductOperation("arthexis_portfolio_policy_revise_visual", "portfolio.policy.revise", {
        "expected_number": CURSOR, "command_id": COMMAND,
        "document": _object({"weights": _object({key: {"type": "integer", "minimum": 0, "maximum": 100}
                                                for key in portfolio.FACTORS}),
            "x_axis": PORTFOLIO_AXIS, "y_axis": PORTFOLIO_AXIS,
            "visual": _object({"size": {"type": "string", "enum": ["equal", *portfolio.FACTORS]},
                "color": {"type": "string", "enum": ["mandatory", "lifecycle", "score"]},
                "shape": {"type": "string", "enum": ["equal", "mandatory", "assessment"]}})})}, portfolio.revise_policy, True),
    ProductOperation("arthexis_portfolio_policy_revise_regions", "portfolio.policy.revise", {
        "expected_number": CURSOR, "command_id": COMMAND,
        "document": _object({"weights": _object({key: {"type": "integer", "minimum": 0, "maximum": 100}
                                                for key in portfolio.FACTORS}),
            "x_axis": PORTFOLIO_AXIS, "y_axis": PORTFOLIO_AXIS,
            "visual": _object({"size": {"type": "string", "enum": ["equal", *portfolio.FACTORS]},
                "color": {"type": "string", "enum": ["mandatory", "lifecycle", "score"]},
                "shape": {"type": "string", "enum": ["equal", "mandatory", "assessment"]}}),
            "regions": _object({"x_split": {"type": "integer", "minimum": 1, "maximum": 99},
                "y_split": {"type": "integer", "minimum": 1, "maximum": 99},
                "labels": {"type": "array", "minItems": 4, "maxItems": 4, "items": {"type": "string", "maxLength": 40}}})})}, portfolio.revise_policy, True),
    ProductOperation("arthexis_portfolio_capture", "portfolio.capture", {
        "expected_number": CURSOR, "graph_id": ID, "policy_id": ID, "command_id": COMMAND,
        "assessments": {"type": "array", "maxItems": 100, "items": _object({
            "revision_id": ID, "factors": _object({key: PORTFOLIO_FACTOR for key in portfolio.FACTORS}),
            "mandatory": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 240}})}}, portfolio.capture, True),
    ProductOperation("arthexis_portfolio_list", "portfolio.list",
        {"after_id": CURSOR, "limit": {**LIMIT, "maximum": 30}}, portfolio.list_snapshots),
    ProductOperation("arthexis_portfolio_inspect", "portfolio.inspect", {"snapshot_id": ID, **PORTFOLIO_PAGE,
        "section": {"type": "string", "enum": ["repositories", "investments"]}}, portfolio.inspect),
    ProductOperation("arthexis_portfolio_rank", "portfolio.rank", {"snapshot_id": ID, **PORTFOLIO_PAGE,
        "alternate_policy_id": NULL_ID}, portfolio.rank),
    ProductOperation("arthexis_portfolio_trajectory", "portfolio.trajectory", {"item_id": ID, "offset": CURSOR,
        "limit": {**LIMIT, "maximum": 20}}, portfolio.trajectory),
)
CENSUS_ID = {"type": "string", "format": "uuid", "maxLength": 36}
DIGEST = {"type": "string", "maxLength": 64}
CENSUS_COUNT = {"type": ["integer", "null"], "minimum": 0, "maximum": 2**53-1}
CENSUS_OPERATIONS = (
    ProductOperation("arthexis_portfolio_census_verify_complete", "portfolio.census.verify_complete", {
        "census_id": CENSUS_ID, "manifest_digest": DIGEST, "manifest_transcript_digest": DIGEST,
        "detail_transcript_digest": DIGEST}, portfolio_census.verify_complete),
    ProductOperation("arthexis_portfolio_partition_empty", "portfolio.partition.empty",
        {"census_id": CENSUS_ID, **PORTFOLIO_PAGE}, portfolio_census.empty_partitions),
    ProductOperation("arthexis_portfolio_census_append", "portfolio.census.append", {
        "census_id": CENSUS_ID, "snapshot_id": ID, "number": ID, "expected_total": CURSOR,
        "final": {"type": "boolean"}, "previous_digest": DIGEST, "command_id": COMMAND,
        "entries": {"type": "array", "maxItems": 30, "items": _object({
            "provider": {"type": "string", "maxLength": 40}, "external_id": ID,
            "name": {"type": "string", "maxLength": 240},
            "status": {"type": "string", "enum": list(portfolio_census.STATUSES)},
            "reason": {"type": "string", "maxLength": 240}, "expected_issues": CENSUS_COUNT,
            "expected_pulls": CENSUS_COUNT})}}, portfolio_census.append, True),
    ProductOperation("arthexis_portfolio_census_append_identities", "portfolio.census.append", {
        "census_id": CENSUS_ID, "snapshot_id": ID, "number": ID, "expected_total": CURSOR,
        "final": {"type": "boolean"}, "previous_digest": DIGEST, "command_id": COMMAND,
        "entries": {"type": "array", "maxItems": 30, "items": _object({
            "provider": {"type": "string", "maxLength": 40}, "external_id": ID,
            "name": {"type": "string", "maxLength": 240},
            "status": {"type": "string", "enum": list(portfolio_census.STATUSES)},
            "reason": {"type": "string", "maxLength": 240}, "expected_issues": CENSUS_COUNT,
            "expected_pulls": CENSUS_COUNT, "source_membership_digest": {"type": ["string", "null"], "maxLength": 64},
            "source_observed_at": {"type": "string", "maxLength": 40}})}}, portfolio_census.append, True),
    ProductOperation("arthexis_portfolio_census_inspect", "portfolio.census.inspect",
        {"census_id": CENSUS_ID, **PORTFOLIO_PAGE}, portfolio_census.inspect),
    ProductOperation("arthexis_portfolio_partition_detail", "portfolio.partition.detail",
        {"census_id": CENSUS_ID, "repository_id": ID, **PORTFOLIO_PAGE}, portfolio_census.partition_detail),
    ProductOperation("arthexis_portfolio_census_verify", "portfolio.census.verify",
        {"census_id": CENSUS_ID, "manifest_digest": DIGEST,
         "page_digests": {"type": "array", "maxItems": 200, "items": DIGEST}}, portfolio_census.verify_pages),
    ProductOperation("arthexis_portfolio_partition_verify", "portfolio.partition.verify",
        {"census_id": CENSUS_ID, "repository_id": ID, "manifest_digest": DIGEST,
         "page_digests": {"type": "array", "maxItems": 334, "items": DIGEST}}, portfolio_census.verify_detail),
)
PORTFOLIO_OPERATIONS += (ProductOperation("arthexis_portfolio_candidates", "portfolio.candidates",
    {"snapshot_id": ID, "offset": CURSOR, "limit": {**LIMIT, "maximum": 20}, "through_id": CURSOR}, portfolio_candidates.candidates),
    ProductOperation("arthexis_portfolio_effort_revise", "portfolio.effort.revise", {
        "snapshot_id": ID, "kind": {"type": "string", "enum": ["issue", "pull"]}, "native_id": ID,
        "expected_number": CURSOR, "effort_minutes": {"type": ["integer", "null"], "minimum": 0, "maximum": 1000000},
        "readiness": {"type": "string", "enum": list(portfolio_effort.READINESS)},
        "reason": {"type": "string", "maxLength": 240}, "command_id": COMMAND}, portfolio_effort.revise, True),
    ProductOperation("arthexis_portfolio_effort_history", "portfolio.effort.history", {
        "snapshot_id": ID, "kind": {"type": "string", "enum": ["issue", "pull"]}, "native_id": ID,
        "offset": CURSOR, "limit": {**LIMIT, "maximum": 20}}, portfolio_effort.history),
    ProductOperation("arthexis_portfolio_effort_watermark", "portfolio.effort.watermark", {"snapshot_id": ID}, portfolio_effort.watermark),
)
SCOPE_OPERATIONS = (
    ProductOperation("arthexis_portfolio_scope_drilldown", "portfolio.scope.drilldown",
        {"snapshot_id": ID, "item_id": ID, **PORTFOLIO_PAGE}, portfolio_scope.drilldown),
    ProductOperation("arthexis_portfolio_scope_capacity", "portfolio.scope.capacity",
        {"snapshot_id": ID, "item_id": ID}, portfolio_scope.capacity),
    ProductOperation("arthexis_portfolio_scope_compare", "portfolio.scope.compare",
        {"before_id": ID, "after_id": ID, "section": {"type": "string", "enum": ["repositories", "investments"]},
         **PORTFOLIO_PAGE}, portfolio_scope.compare),
)
FEEDBACK_PAGE = {"after_id": CURSOR, "limit": {**LIMIT, "maximum": 30}}
FEEDBACK_TEXT = {"type": "string", "maxLength": 240}
FEEDBACK_OPERATIONS = (
    ProductOperation("arthexis_feedback_submit_manual", "feedback.manual", {"command_id": COMMAND,
        "envelope": _object({"schema_version": {"type": "integer", "enum": [1]},
            "product_id": ID, "release_id": ID, "component_id": ID, "event_id": COMMAND,
            "kind": {"type": "string", "enum": ["incident", "suggestion"]},
            "code": {"type": "string", "maxLength": 32},
            "severity": {"type": "string", "enum": list(feedback.SEVERITIES)},
            "observed_at": {"type": "string", "maxLength": 40}, "summary": FEEDBACK_TEXT})},
        feedback.submit_manual, True),
    ProductOperation("arthexis_feedback_inbox", "feedback.inbox",
        {"product_id": ID, **FEEDBACK_PAGE}, feedback.inbox),
    ProductOperation("arthexis_feedback_receipts", "feedback.receipts",
        {"cohort_id": ID, **FEEDBACK_PAGE}, feedback.receipts),
    ProductOperation("arthexis_feedback_triage", "feedback.triage",
        {"cohort_id": ID, "expected_number": CURSOR, "reviewed_through_id": ID, "status": {"type": "string", "enum": list(feedback.STATUSES)},
         "demand_id": NULL_ID, "issue_id": NULL_ID, "record_id": NULL_ID,
         "demand_kind": {"type": ["string", "null"], "enum": ["proposal", "request"]},
         "reason": FEEDBACK_TEXT, "command_id": COMMAND}, feedback.triage, True),
    ProductOperation("arthexis_feedback_history", "feedback.history",
        {"cohort_id": ID, **FEEDBACK_PAGE}, feedback.history),
    ProductOperation("arthexis_feedback_erase_text", "feedback.erase",
        {"receipt_pk": ID, "command_id": COMMAND}, feedback.erase_text, True),
)
SUSTAINABILITY_AMOUNT = {"type": ["integer", "null"], "minimum": 0, "maximum": portfolio_sustainability.MAX_CENTS}
PORTFOLIO_OPERATIONS += (
    ProductOperation("arthexis_portfolio_sustainability_preview", "portfolio.sustainability.preview", {
        "snapshot_id": ID,
        "cash": _object(dict.fromkeys(portfolio_sustainability.CASH_FIELDS, SUSTAINABILITY_AMOUNT)),
        "infrastructure": {"type": "array", "minItems": 1, "maxItems": 100, "items": _object({
            "reference": {"type": "string", "maxLength": 120},
            "category": {"type": "string", "enum": list(portfolio_sustainability.CATEGORIES)},
            "unpaid_cents": SUSTAINABILITY_AMOUNT,
        })},
    }, portfolio_sustainability.preview),
)
PORTFOLIO_OPERATIONS += (
    ProductOperation("arthexis_portfolio_energy_funding_preview", "portfolio.energy_funding.preview", {
        "snapshot_id": ID,
        "cash": _object(dict.fromkeys(portfolio_energy_funding.CASH_FIELDS, SUSTAINABILITY_AMOUNT)),
        "account_costs": {"type": "array", "maxItems": 100, "items": _object({
            "account_id": ID, "cost_reference": {"type": "string", "maxLength": 120},
            "supply_price_units": {**SUSTAINABILITY_AMOUNT, "maximum": purchases.MAX_PRICE},
            "unpaid_supply_cents": SUSTAINABILITY_AMOUNT,
        })},
        "infrastructure": PORTFOLIO_OPERATIONS[-1].properties["infrastructure"],
    }, portfolio_energy_funding.preview),
)
FINANCIAL_STATEMENT = _object({
    **{field: {"type": "string", "maxLength": 120} for field in
       ("provider", "pool", "reference")},
    "namespace": {"type": "string", "maxLength": 36},
    **{field: {"type": "string", "maxLength": 64} for field in
       ("snapshot_digest", "payload_digest")},
    "currency": {"type": "string", "enum": ["MXN"]},
    "as_of": ID, "observed_at": ID,
})
PORTFOLIO_OPERATIONS += (
    ProductOperation("arthexis_portfolio_financial_evidence_preview", "portfolio.financial_evidence.preview", {
        **PORTFOLIO_OPERATIONS[-1].properties,
        "cash_statement": FINANCIAL_STATEMENT, "cost_statement": FINANCIAL_STATEMENT,
        "cash_signature": {"type": "string", "maxLength": 64},
        "cost_signature": {"type": "string", "maxLength": 64},
    }, portfolio_financial_evidence.preview),
)
ENERGY_OPERATIONS = (
    ProductOperation("arthexis_energy_purchase_record", "energy.purchase.record", {
        "account_id": ID, "tariff_id": ID,
        "price_units": {**ID, "maximum": purchases.MAX_PRICE},
        "energy_units": {**ID, "maximum": purchases.MAX_UNITS},
        "amount_cents": {**ID, "maximum": purchases.MAX_UNITS},
        **{field: {"type": "string", "maxLength": 120} for field in ("provider", "merchant", "payment_id")},
        "evidence_digest": {"type": "string", "maxLength": 64},
        "command_id": COMMAND,
    }, purchases.record, True),
    ProductOperation("arthexis_energy_purchase_inspect", "energy.purchase.inspect",
                     {"receipt_id": ID}, purchases.inspect),
    ProductOperation("arthexis_energy_payment_reconcile", "energy.payment.reconcile", {
        "receipt_id": ID, "signature": {"type": "string", "maxLength": 64},
        "statement": _object({
            **{field: {"type": "string", "maxLength": 120} for field in payment_evidence.IDENTITY_FIELDS},
            "purchase_binding": {"type": "string", "maxLength": 64},
            "currency": {"type": "string", "enum": ["MXN"]},
            "status": {"type": "string", "enum": list(payment_evidence.STATUSES)},
            "observed_at": ID,
            **{field: {**CURSOR, "maximum": purchases.MAX_UNITS} for field in payment_evidence.AMOUNTS},
        }),
    }, payment_evidence.reconcile),
)
ENERGY_OPERATIONS += (
    ProductOperation("arthexis_energy_reversal_record", "energy.reversal.record", {
        "purchase_id": ID, "expected_previous_id": NULL_ID, "command_id": COMMAND,
        **{key: value for key, value in ENERGY_OPERATIONS[-1].properties.items() if key != "receipt_id"},
    }, reversals.record, True),
    ProductOperation("arthexis_energy_reversal_inspect", "energy.reversal.inspect",
                     {"receipt_id": ID}, reversals.inspect),
)
ENERGY_OPERATIONS += (
    ProductOperation("arthexis_energy_consumption_record", "energy.consumption.record", {
        "command_id": COMMAND,
        "report_signature": {"type": "string", "maxLength": 64},
        "attribution_signature": {"type": "string", "maxLength": 64},
        "report": _object({
            "source": {"type": "string", "maxLength": 120},
            **{field: {"type": "string", "maxLength": 64} for field in ("session_ref", "revision")},
            "status": {"type": "string", "enum": ["finalized"]},
            "energy_units": {**CURSOR, "maximum": purchases.MAX_UNITS},
            "ended_at": ID, "observed_at": ID,
        }),
        "attribution": _object({
            **{field: {"type": "string", "maxLength": 120} for field in ("authority", "account_key")},
            "report_digest": {"type": "string", "maxLength": 64},
            "account_id": ID, "namespace": {"type": "string", "maxLength": 36}, "observed_at": ID,
        }),
    }, consumption.record, True),
    ProductOperation("arthexis_energy_consumption_inspect", "energy.consumption.inspect",
                     {"receipt_id": ID}, consumption.inspect),
)
ENERGY_OPERATIONS += (
    ProductOperation("arthexis_energy_allocation_preview", "energy.allocation.preview",
                     {"account_id": ID}, allocation.preview),
)
ALL_OPERATIONS = OPERATIONS + STRATEGIC_OPERATIONS + DEPENDENCY_OPERATIONS + PORTFOLIO_OPERATIONS + CENSUS_OPERATIONS + SCOPE_OPERATIONS + FEEDBACK_OPERATIONS + ENERGY_OPERATIONS
_BY_NAME = {operation.name: operation for operation in ALL_OPERATIONS}


def catalog(operations=OPERATIONS):
    """Return detached versioned input contracts, not grants or live tool declarations."""
    return {"version": 1, "operations": [op.declaration() for op in operations]}


def _validate(value, schema):
    kinds = schema["type"]
    if isinstance(kinds, str):
        kinds = [kinds]
    if value is None and "null" in kinds:
        return
    types = {"integer": int, "string": str, "object": dict, "array": list, "null": type(None), "boolean": bool}
    if not any(type(value) is types[kind] for kind in kinds):
        raise ConfigurationError("Invalid product operation argument type.")
    if (("minimum" in schema and value < schema["minimum"])
            or ("maximum" in schema and value > schema["maximum"])):
        raise ConfigurationError("Product operation integer out of range.")
    if "maxLength" in schema and len(value) > schema["maxLength"]:
        raise ConfigurationError("Product operation string too long.")
    if "enum" in schema and value not in schema["enum"]:
        raise ConfigurationError("Unsupported product operation value.")
    if "properties" in schema:
        properties = schema["properties"]
        if not set(schema.get("required", properties)) <= value.keys() <= properties.keys():
            raise ConfigurationError("Invalid product operation object fields.")
        for key in value:
            _validate(value[key], properties[key])
    if "items" in schema:
        if not schema.get("minItems", 0) <= len(value) <= schema["maxItems"]:
            raise ConfigurationError("Invalid product operation array size.")
        for item in value:
            _validate(item, schema["items"])


def call(*, actor, operation, arguments):
    """Call only a listed domain operation; caller must supply verified actor."""
    if type(operation) is not str or operation not in _BY_NAME:
        raise ConfigurationError("Unknown product operation.")
    op = _BY_NAME[operation]
    canonical_json(arguments)
    _validate(arguments, op.input_schema())
    values = dict(arguments)
    if "command_id" in values:
        try:
            command = UUID(values["command_id"])
        except ValueError as exc:
            raise ConfigurationError("Invalid command UUID.") from exc
        if str(command) != values["command_id"]:
            raise ConfigurationError("Canonical command UUID required.")
        values["command_id"] = command
    if op.handler is strategic_links.acceptance_preview:
        # A pending refresh must commit before the caller retries this preview.
        result = op.handler(actor=actor, **values)
        canonical_json(result)
        _validate(result, RESULTS[op.name])
        return result
    with transaction.atomic():
        result = op.handler(actor=actor, **values)
        canonical_json(result)
        _validate(result, RESULTS[op.name])
        return result
