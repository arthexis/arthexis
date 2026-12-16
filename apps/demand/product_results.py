"""Closed result shapes shared by all product presentation adapters."""

ID = {"type": "integer", "minimum": 1, "maximum": 2**53 - 1}
NULL_ID = {**ID, "type": ["integer", "null"]}
STRING = {"type": "string"}
BOOLEAN = {"type": "boolean"}
HASH = {"type": "string", "maxLength": 64}
SHA = {"type": "string", "maxLength": 40}
NULL_SHA = {**SHA, "type": ["string", "null"]}


def obj(**properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def array(items, maximum=200):
    return {"type": "array", "items": items, "maxItems": maximum}


def nullable(schema):
    return {**schema, "type": [schema["type"], "null"]}


def page(name, item):
    return obj(**{name: array(item, 100), "next_cursor": NULL_ID})


COMPONENT = obj(key=STRING, repository_id=ID,
                role={"type": "string", "enum": ["core", "supporting", "optional"]},
                purpose={"type": "string", "maxLength": 240})
COMPONENT["required"] = ["key", "repository_id"]


PRODUCT = obj(product_id=ID, key=STRING, revision=ID, name=STRING, lifecycle=STRING,
              metadata={"type": "object"}, metadata_schema_id=NULL_ID,
              components=array(COMPONENT), digest=HASH, owner_epoch=ID)
ARTIFACT = obj(id=ID, component_id=ID, **{"component__key": STRING}, key=STRING,
               sha256=HASH, source_revision=SHA, package_decision_id=ID, pull_observation_id=ID)
RELEASE = obj(release_id=ID, product_id=ID, product_revision_id=ID, version=STRING,
              digest=HASH, owner_epoch=ID, artifact_evidence=STRING, artifacts=array(ARTIFACT))
SUPPORT = obj(number=ID, status=STRING, reason=STRING, digest=HASH, actor_id=ID,
              owner_epoch=ID, created_at=STRING)
STATE = obj(source_revision=NULL_SHA, staged_revision=NULL_SHA, activated_revision=NULL_SHA,
            installation_state=STRING, runtime_state=STRING)
OBSERVATION = obj(id=NULL_ID, digest=nullable(HASH), status=STRING)

RESULTS = {
    "arthexis_product_list": page("products", obj(product_id=ID, key=STRING, number=ID, name=STRING,
                                                   lifecycle=STRING, digest=HASH)),
    "arthexis_product_describe": PRODUCT,
    "arthexis_product_revise": PRODUCT,
    "arthexis_release_list": page("releases", obj(id=ID, version=STRING, revision_id=ID, digest=HASH)),
    "arthexis_release_describe": RELEASE,
    "arthexis_release_declare": RELEASE,
    "arthexis_installation_list": page("installations", obj(id=ID, artifact_id=ID, plan_id=ID, target=STRING)),
    "arthexis_installation_link": obj(installation_id=ID),
    "arthexis_installation_describe": obj(installation_id=ID, artifact_id=ID, plan_id=ID, target=STRING,
        artifact_digest_verified=BOOLEAN, provider=STRING, desired_revision=SHA, observation=OBSERVATION,
        current=STATE, historical=nullable(STATE), desired_activated=BOOLEAN, runtime_healthy=BOOLEAN),
    "arthexis_artifact_lineage": obj(artifact_id=ID, package_id=ID, package_decision_id=ID, demand_id=ID,
        pull_id=ID, pull_observation_id=ID, issue_link_scope=STRING, issue_ids=array(ID, 100), next_cursor=NULL_ID),
    "arthexis_artifact_history": obj(artifact_id=ID, package_id=ID, package_decision_id=ID,
        package_evidence_digest=HASH, accepted_at=STRING, demand_id=ID, pull_observation_id=ID,
        pull_digest=HASH, issue_link_scope=STRING, issue_links=array(obj(id=ID, issue_id=ID), 100),
        next_cursor=NULL_ID),
    "arthexis_installation_history": obj(installation_id=ID, plan_id=ID, plan_digest=HASH, target=STRING,
        decisions=array(obj(id=ID, execution_id=ID, kind=STRING, digest=HASH, revision=SHA,
                            matches_artifact_source=BOOLEAN, created_at=STRING), 100),
        next_cursor=NULL_ID),
    "arthexis_support_inspect": obj(release_id=ID, effective_status=STRING, retired_product=BOOLEAN,
        latest=nullable(SUPPORT), history=array(SUPPORT, 100), next_cursor=NULL_ID),
    "arthexis_support_revise": SUPPORT,
}


STRATEGIC = obj(item_id=ID, key=STRING, kind=STRING, parent_id=NULL_ID, revision=ID,
                title=STRING, outcome=STRING, criteria=array(STRING, 64), constraints=array(STRING, 64),
                lifecycle=STRING, product_revision_ids=array(ID, 100), digest=HASH,
                actor_id=ID, owner_epoch=ID, metadata={"type": "object"}, metadata_schema_id=NULL_ID, delivery_status=STRING)
LINK = obj(kind=STRING, target_id=ID)
LINK_SET = obj(link_set_id=ID, strategic_revision_id=ID, number=ID, reason=STRING,
               digest=HASH, actor_id=ID, owner_epoch=ID, links=array(LINK, 100))
CRITERION = {"type": "integer", "minimum": 0, "maximum": 63}
VERIFICATION = obj(criterion=CRITERION, kind=STRING, evidence_id=ID, check=STRING, reason=STRING,
                   evidence_digest=HASH, scope=STRING)
ACCEPTANCE_EVIDENCE = obj(strategic_revision_id=ID, strategic_digest=HASH, link_set_id=ID,
                          link_digest=HASH, criteria=array(VERIFICATION, 64),
                          prerequisite_acceptance_ids=array(ID, 100))
# Optional on new live decisions; historical fixture receipts keep their exact shape.
ACCEPTANCE_EVIDENCE["properties"]["github_work"] = array(obj(repository_id=ID, digest=HASH), 200)
ACCEPTANCE = obj(acceptance_id=ID, link_set_id=ID, evidence_digest=HASH,
                 evidence=ACCEPTANCE_EVIDENCE, actor_id=ID, owner_epoch=ID, created_at=STRING)
RESULTS.update({
    "arthexis_strategy_list": page("items", obj(item_id=ID, key=STRING, kind=STRING, parent_id=NULL_ID,
                                               number=ID, title=STRING, lifecycle=STRING, digest=HASH)),
    "arthexis_strategy_describe": STRATEGIC,
    "arthexis_strategy_revise": STRATEGIC,
    "arthexis_strategy_links_replace": LINK_SET,
    "arthexis_strategy_links_inspect": obj(strategic_revision_id=ID, link_set=nullable(LINK_SET)),
    "arthexis_strategy_acceptance_preview": obj(evidence=ACCEPTANCE_EVIDENCE, evidence_digest=HASH),
    "arthexis_strategy_accept": ACCEPTANCE,
    "arthexis_strategy_references": obj(kind=STRING, target_id=ID, native_identity_count=ID,
        current_reference_count={"type": "integer", "minimum": 0, "maximum": 2**53 - 1},
        unlinked_current=BOOLEAN, references=array(obj(link_id=ID, item_id=ID, key=STRING,
            revision=ID, link_revision=ID, current=BOOLEAN, archived=BOOLEAN), 100), next_cursor=NULL_ID),
    "arthexis_strategy_acceptance_detail": obj(acceptance=ACCEPTANCE, current=BOOLEAN),
    "arthexis_strategy_acceptance_history": obj(link_set_id=ID, acceptances=array(obj(
        acceptance_id=ID, evidence_digest=HASH, actor_id=ID, owner_epoch=ID, created_at=STRING, current=BOOLEAN), 20),
        next_cursor=NULL_ID),
    "arthexis_strategy_aggregate": obj(kind=STRING, scope=STRING, item_ids=array(ID, 100),
        archived_item_ids=array(ID, 100), unreviewed_item_ids=array(ID, 100),
        reference_count={"type": "integer", "minimum": 0, "maximum": 2**53 - 1},
        unique_count={"type": "integer", "minimum": 0, "maximum": 2**53 - 1},
        target_ids=array(ID, 100), next_cursor=NULL_ID),
    "arthexis_strategy_delivery": obj(strategic_revision_id=ID, link_set_id=NULL_ID, links_reviewed=BOOLEAN,
        work=array(obj(kind=STRING, target_id=ID, status=STRING), 100), implementation=STRING,
        acceptance=nullable(ACCEPTANCE), acceptance_current=BOOLEAN, release_status=STRING, publication_verified=BOOLEAN),
})


COUNT = {"type": "integer", "minimum": 0, "maximum": 2**53 - 1}
GRAPH_SUMMARY = dict(snapshot_id=ID, number=ID, digest=HASH, node_count=COUNT,
                     edge_count=COUNT, scope=STRING, global_census_verified=BOOLEAN,
                     work_count=COUNT, work_membership_sealed=BOOLEAN, freshness_days=ID)
GRAPH_COVERAGE = obj(repository_id=ID, status=STRING, source_revision=NULL_SHA, observed_at=STRING, reason=STRING)
GRAPH_EDGE = obj(consumer=STRING, supplier=STRING, kind=STRING, evidence={"type": "object"})
GRAPH_PAGE = dict(total=COUNT, next_cursor=NULL_ID)
RESULTS.update({
    "arthexis_dependency_capture": obj(**GRAPH_SUMMARY),
    "arthexis_dependency_incremental": obj(**GRAPH_SUMMARY),
    "arthexis_dependency_list": page("snapshots", obj(**GRAPH_SUMMARY)),
    "arthexis_dependency_inspect": obj(**GRAPH_SUMMARY, section=STRING, **GRAPH_PAGE,
                                     items=array({"type": "object"}, 30)),
    "arthexis_dependency_impact": obj(**GRAPH_SUMMARY, root=STRING, direction=STRING, as_of=STRING,
        interpretation=STRING, root_coverage=STRING, coverage_gaps=COUNT, **GRAPH_PAGE,
        items=array(obj(key=STRING, distance=ID, coverage=STRING, confidence=STRING, via=STRING, edge_digest=HASH), 100)),
    "arthexis_dependency_cycles": obj(**GRAPH_SUMMARY, cyclic_component_count=COUNT, **GRAPH_PAGE,
                                     items=array(obj(component=STRING, key=STRING, size=ID), 100)),
    "arthexis_dependency_affected": obj(**GRAPH_SUMMARY, root=STRING, association_scope=STRING, **GRAPH_PAGE,
                                       items=array(obj(kind=STRING, target_id=ID), 100)),
    "arthexis_dependency_extract": obj(coverage=GRAPH_COVERAGE, supported_files=COUNT, unsupported_files=COUNT,
                                      unresolved_declarations=COUNT, gaps=array(obj(path=STRING, index=COUNT, reason=STRING), 52),
                                      edges=array(GRAPH_EDGE, 40)),
})


PORTFOLIO_SUMMARY = dict(snapshot_id=ID, number=ID, digest=HASH, graph_id=ID, policy_id=ID,
    repository_count=COUNT, investment_count=COUNT, scope=STRING,
    provider_census_verified=BOOLEAN, analysis_consumption_verified=BOOLEAN)
RESULTS.update({
    "arthexis_portfolio_policy_revise": obj(policy_id=ID, number=ID, digest=HASH, document={"type": "object"}),
    "arthexis_portfolio_policy_revise_visual": obj(policy_id=ID, number=ID, digest=HASH, document={"type": "object"}),
    "arthexis_portfolio_policy_revise_regions": obj(policy_id=ID, number=ID, digest=HASH, document={"type": "object"}),
    "arthexis_portfolio_capture": obj(**PORTFOLIO_SUMMARY),
    "arthexis_portfolio_list": page("snapshots", obj(**PORTFOLIO_SUMMARY)),
    "arthexis_portfolio_inspect": obj(**PORTFOLIO_SUMMARY, section=STRING, **GRAPH_PAGE,
        items=array({"type": "object"}, 30)),
    "arthexis_portfolio_rank": obj(**PORTFOLIO_SUMMARY, evaluated_policy_id=ID, policy_digest=HASH,
        what_if=BOOLEAN, interpretation=STRING, **GRAPH_PAGE, items=array({"type": "object"}, 30)),
    "arthexis_portfolio_trajectory": obj(item_id=ID, **GRAPH_PAGE, items=array({"type": "object"}, 20)),
})


CENSUS_SUMMARY = dict(census_id=STRING, snapshot_id=ID, expected_total=COUNT, enumerated_total=COUNT,
    union_total=COUNT, final=BOOLEAN, fixture_enumeration_complete=BOOLEAN, fixture_work_counts_reconciled=BOOLEAN, fixture_work_identities_reconciled=BOOLEAN,
    provider_census_verified=BOOLEAN, chain_digest=HASH, manifest_digest=HASH)
CENSUS_ROW = obj(provider=STRING, external_id=ID, repository_id=NULL_ID, name=STRING, status=STRING,
    reason=STRING, expected_issues=nullable(COUNT), expected_pulls=nullable(COUNT),
    observed_issues=nullable(COUNT), observed_pulls=nullable(COUNT), dependency_coverage=STRING,
    work_digest=nullable(HASH), source_membership_status=STRING,
    source_membership_digest=nullable(HASH), local_membership_digest=nullable(HASH), source_observed_at=nullable(STRING))
RESULTS.update({
    "arthexis_portfolio_census_append": obj(census_id=STRING, number=ID, digest=HASH, final=BOOLEAN),
    "arthexis_portfolio_census_append_identities": obj(census_id=STRING, number=ID, digest=HASH, final=BOOLEAN),
    "arthexis_portfolio_census_inspect": obj(**CENSUS_SUMMARY, **GRAPH_PAGE, page_digest=HASH, items=array(CENSUS_ROW, 30)),
    "arthexis_portfolio_partition_detail": obj(manifest_digest=HASH, repository_id=ID, work_digest=HASH,
        **GRAPH_PAGE, page_digest=HASH, items=array({"type": "object"}, 30)),
    "arthexis_portfolio_census_verify": obj(census_id=STRING, manifest_digest=HASH, expected_pages=COUNT,
        submitted_pages=COUNT, manifest_transcript_verified=BOOLEAN, analysis_consumption_verified=BOOLEAN),
    "arthexis_portfolio_candidates": obj(**PORTFOLIO_SUMMARY, unique_candidate_count=COUNT,
        linked_investment_reference_count=COUNT, effort_total=nullable(COUNT), known_effort_minutes=COUNT,
        unknown_effort_count=COUNT, effort_unit=STRING, through_id=COUNT, interpretation=STRING,
        **GRAPH_PAGE, items=array(obj(kind=STRING, native_id=ID, repository_id=ID, number=ID, action=STRING,
            investment_ids=array(ID, 30), investment_reference_count=COUNT, investment_ids_truncated=BOOLEAN,
            score_bp=nullable(COUNT), mandatory=BOOLEAN, affected_repository_count=COUNT, dependency_coverage=STRING,
            affected_repository_keys=array(STRING, 10), affected_keys_truncated=BOOLEAN, readiness=STRING, issue_evidence=STRING,
            estimate_id=NULL_ID, estimate_digest=nullable(HASH),
            pull_evidence=obj(status=STRING, observation_id=NULL_ID, digest=nullable(HASH), head=NULL_SHA, base=NULL_SHA, draft=nullable(BOOLEAN), mergeability=STRING,
                              blocker_count=COUNT, blockers=array(STRING, 10)),
            effort=nullable(COUNT), capacity_context=STRING, available_slots=nullable(COUNT),
            other_active_contexts=nullable(COUNT), switching_cost_minutes=nullable(COUNT), reason=STRING, counterargument=STRING), 20)),
})


WORK_ESTIMATE = obj(estimate_id=ID, number=ID, digest=HASH, snapshot_id=ID, work_id=ID,
    work_digest=HASH, kind=STRING, native_id=ID, expected_number=COUNT, effort_minutes=nullable(COUNT),
    readiness=STRING, reason=STRING)
RESULTS.update({
    "arthexis_portfolio_partition_verify": obj(repository_id=ID, manifest_digest=HASH,
        expected_pages=COUNT, submitted_pages=COUNT, detail_transcript_verified=BOOLEAN, analysis_consumption_verified=BOOLEAN),
    "arthexis_portfolio_effort_revise": WORK_ESTIMATE,
    "arthexis_portfolio_effort_history": obj(snapshot_id=ID, **GRAPH_PAGE, items=array(WORK_ESTIMATE, 20)),
    "arthexis_portfolio_effort_watermark": obj(snapshot_id=ID, through_id=COUNT),
})


RESULTS.update({
    "arthexis_portfolio_census_verify_complete": obj(census_id=STRING, manifest_digest=HASH,
        manifest_pages=COUNT, local_partitions=COUNT, detail_pages=COUNT,
        manifest_transcript_verified=BOOLEAN, detail_transcript_verified=BOOLEAN,
        complete_local_transcript_verified=BOOLEAN, fixture_enumeration_complete=BOOLEAN,
        fixture_work_counts_reconciled=BOOLEAN, fixture_work_identities_reconciled=BOOLEAN, analysis_consumption_verified=BOOLEAN, provider_census_verified=BOOLEAN),
    "arthexis_portfolio_partition_empty": obj(census_id=STRING, manifest_digest=HASH, **GRAPH_PAGE,
        items=array(obj(repository_id=ID, work_digest=HASH, page_digest=HASH), 30)),
})

RESULTS.update({
    "arthexis_portfolio_scope_drilldown": obj(snapshot_id=ID, snapshot_digest=HASH, item_id=ID, scope_digest=HASH,
        **GRAPH_PAGE, items=array(obj(kind=STRING, target_id=ID, strategic_revision_id=ID), 30)),
    "arthexis_portfolio_scope_capacity": obj(snapshot_id=ID, snapshot_digest=HASH, item_id=ID,
        workspace_evidence={"type": "object"}, workspace_digest=nullable(HASH),
        linked_active_count=nullable(COUNT), other_active_count=nullable(COUNT),
        switching_cost_minutes=nullable(COUNT), interpretation=STRING),
    "arthexis_portfolio_scope_compare": obj(before_id=ID, after_id=ID, before_digest=HASH, after_digest=HASH,
        policy_changed=BOOLEAN, section=STRING, **GRAPH_PAGE, items=array(obj(provider=STRING, identity=ID,
        status=STRING, before_digest=nullable(HASH), after_digest=nullable(HASH),
        before_score_bp=nullable(COUNT), after_score_bp=nullable(COUNT),
        before_coverage=nullable(STRING), after_coverage=nullable(STRING)), 30)),
})


FEEDBACK_TRIAGE = obj(cohort_id=ID, number=ID, reviewed_through_id=ID, status=STRING, demand_id=NULL_ID, issue_id=NULL_ID,
    reason=STRING, actor_id=ID, owner_epoch=ID, digest=HASH)
RESULTS.update({
    "arthexis_feedback_submit_manual": obj(receipt_id=STRING, status=STRING),
    "arthexis_feedback_inbox": page("cohorts", obj(cohort_id=ID, product_id=ID, release_id=ID, component_id=ID,
        kind=STRING, code=STRING, fingerprint=HASH, count=COUNT, unreviewed_count=COUNT, latest_receipt_id=ID,
        latest_received_at=STRING, triage=nullable(FEEDBACK_TRIAGE))),
    "arthexis_feedback_receipts": page("receipts", obj(id=ID, receipt_id=STRING, severity=STRING,
        observed_at=STRING, received_at=STRING, summary=nullable(STRING), text_state=STRING)),
    "arthexis_feedback_triage": FEEDBACK_TRIAGE,
    "arthexis_feedback_history": page("revisions", FEEDBACK_TRIAGE),
    "arthexis_feedback_erase_text": obj(receipt_pk=ID, erased=BOOLEAN),
})


SUSTAINABILITY_MONEY = {"type": ["integer", "null"], "minimum": 0, "maximum": 2**53 - 1}
RESULTS["arthexis_portfolio_sustainability_preview"] = obj(
    version={"type": "integer", "enum": [1]}, currency={"type": "string", "enum": ["MXN"]},
    snapshot_id=ID, snapshot_digest=HASH, evidence_verified={"type": "boolean", "enum": [False]},
    spending_authorized={"type": "boolean", "enum": [False]}, digest=HASH,
    cash=obj(**dict.fromkeys(("settled_unspent_cash", "energy_delivery_reserve", "refund_reserve",
                             "other_obligations", "prior_commitments"), SUSTAINABILITY_MONEY)),
    infrastructure=array(obj(reference=STRING, category=STRING, unpaid_cents=SUSTAINABILITY_MONEY), 100),
    missing=array(STRING, 105),
    **dict.fromkeys(("available_cents", "reserve_shortfall_cents", "infrastructure_due_cents",
                     "funding_ceiling_cents", "funding_gap_cents", "coverage_bp"), SUSTAINABILITY_MONEY),
)

PURCHASE_RECEIPT = obj(
    receipt_id=ID, ledger_id=ID, digest=HASH, owner_epoch=ID,
    payment_provider_verified={"type": "boolean", "enum": [False]},
    version={"type": "integer", "enum": [1]},
    currency={"type": "string", "enum": ["MXN"]},
    account_id=ID, tariff_id=ID, price_units=ID, energy_units=ID, amount_cents=ID,
    provider=STRING, merchant=STRING, payment_id=STRING, evidence_digest=HASH,
    verification={"type": "string", "enum": ["owner_attested_settlement"]},
)
RESULTS.update({name: PURCHASE_RECEIPT for name in
                ("arthexis_energy_purchase_record", "arthexis_energy_purchase_inspect")})

RESULTS["arthexis_energy_payment_reconcile"] = obj(
    version={"type": "integer", "enum": [1]}, receipt_id=ID, receipt_digest=HASH,
    statement_digest=HASH, digest=HASH, status=STRING,
    currency={"type": "string", "enum": ["MXN"]}, observed_at=ID,
    captured_cents=SUSTAINABILITY_MONEY, refunded_cents=SUSTAINABILITY_MONEY,
    charged_back_cents=SUSTAINABILITY_MONEY, remaining_settled_cents=SUSTAINABILITY_MONEY,
    nominal_reversed_energy_units=SUSTAINABILITY_MONEY,
    requires_reconciliation=BOOLEAN,
    fixture_signature_verified={"type": "boolean", "enum": [True]},
    payment_provider_verified={"type": "boolean", "enum": [False]},
    credit_mutation_authorized={"type": "boolean", "enum": [False]},
    spending_authorized={"type": "boolean", "enum": [False]},
)

REVERSAL_RECEIPT = obj(
    receipt_id=ID, ledger_id=ID, digest=HASH, owner_epoch=ID,
    version={"type": "integer", "enum": [1]}, purchase_id=ID, purchase_digest=HASH,
    previous_id=NULL_ID, previous_digest=nullable(HASH),
    statement=obj(provider=STRING, merchant=STRING, payment_id=STRING,
                  purchase_binding=HASH, currency=STRING, status=STRING,
                  observed_at=ID, captured_cents=SUSTAINABILITY_MONEY,
                  refunded_cents=SUSTAINABILITY_MONEY, charged_back_cents=SUSTAINABILITY_MONEY),
    statement_digest=HASH, refund_delta_cents=SUSTAINABILITY_MONEY,
    chargeback_delta_cents=SUSTAINABILITY_MONEY, remaining_settled_cents=SUSTAINABILITY_MONEY,
    nominal_reversed_energy_units=SUSTAINABILITY_MONEY,
    allocation_status={"type": "string", "enum": ["unresolved"]},
    payment_provider_verified={"type": "boolean", "enum": [False]},
)
RESULTS.update({name: REVERSAL_RECEIPT for name in
                ("arthexis_energy_reversal_record", "arthexis_energy_reversal_inspect")})

CONSUMPTION_RECEIPT = obj(
    receipt_id=ID, digest=HASH, owner_epoch=ID, version={"type": "integer", "enum": [1]},
    report=obj(source=STRING, session_ref=HASH, revision=HASH, status=STRING,
               energy_units=SUSTAINABILITY_MONEY, ended_at=ID, observed_at=ID),
    attribution=obj(authority=STRING, report_digest=HASH, account_id=ID,
                    account_key=STRING, namespace=STRING, observed_at=ID),
    verification={"type": "string", "enum": ["dual_fixture_authenticated"]},
    provider_verified={"type": "boolean", "enum": [False]},
    allocation_status={"type": "string", "enum": ["unresolved"]},
    credit_mutation_authorized={"type": "boolean", "enum": [False]},
)
RESULTS.update({name: CONSUMPTION_RECEIPT for name in
                ("arthexis_energy_consumption_record", "arthexis_energy_consumption_inspect")})

ALLOCATION_UNITS = SUSTAINABILITY_MONEY
RESULTS["arthexis_energy_allocation_preview"] = obj(
    version={"type": "integer", "enum": [1]}, policy=STRING, account_id=ID, digest=HASH,
    lots=array(obj(purchase_id=ID, purchase_digest=HASH, issued_at=ID,
                   issued_units=ALLOCATION_UNITS, original_price_units=ID,
                   reserved_reversal_units=ALLOCATION_UNITS, reversal_digests=array(HASH, 100),
                   net_posted_cents=SUSTAINABILITY_MONEY, allocated_units=ALLOCATION_UNITS,
                   blocked_units=ALLOCATION_UNITS, remaining_units=ALLOCATION_UNITS), 100),
    sessions=array(obj(receipt_id=ID, receipt_digest=HASH, ended_at=ID, energy_units=ALLOCATION_UNITS,
                       allocations=array(obj(purchase_id=ID, energy_units=ALLOCATION_UNITS), 100),
                       unallocated_units=ALLOCATION_UNITS), 100),
    **dict.fromkeys(("issued_units", "allocated_units", "remaining_units", "blocked_units",
                     "reserved_reversal_units", "unallocated_units", "net_posted_cents",
                     "remaining_face_value_cents_ceiling", "delivery_reserve_cents",
                     "spendable_cash_cents"), SUSTAINABILITY_MONEY),
    coverage_verified={"type": "boolean", "enum": [False]},
    credit_mutation_authorized={"type": "boolean", "enum": [False]},
    spending_authorized={"type": "boolean", "enum": [False]},
)

RESULTS["arthexis_portfolio_energy_funding_preview"] = obj(
    **RESULTS["arthexis_portfolio_sustainability_preview"]["properties"],
    account_costs=array(obj(account_id=ID, cost_reference=STRING,
        supply_price_units=SUSTAINABILITY_MONEY, unpaid_supply_cents=SUSTAINABILITY_MONEY,
        allocation_digest=HASH, delivery_exposure_units=ALLOCATION_UNITS,
        unallocated_units=ALLOCATION_UNITS, future_supply_cents=SUSTAINABILITY_MONEY,
        total_supply_reserve_cents=SUSTAINABILITY_MONEY), 100),
)

FINANCIAL_STATEMENT = obj(provider=STRING, pool=STRING, reference=STRING, namespace=STRING,
    snapshot_digest=HASH, payload_digest=HASH, currency=STRING, as_of=ID, observed_at=ID)
RESULTS["arthexis_portfolio_financial_evidence_preview"] = obj(
    **RESULTS["arthexis_portfolio_energy_funding_preview"]["properties"],
    funding_digest=HASH, cash_statement=FINANCIAL_STATEMENT, cost_statement=FINANCIAL_STATEMENT,
    fixture_signatures_verified={"type": "boolean", "enum": [True]},
)
