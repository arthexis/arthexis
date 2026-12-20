"""Read-only next-work suggestions derived from sealed graph evidence."""

from collections import defaultdict
from datetime import datetime, timedelta

from apps.configuration.codec import digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph, portfolio, portfolio_effort
from .change_fixtures import blockers, validate
from .models import IssueLink, PullObservation, StrategicLinkSet, StrategicRevision
from .products import _int
from .strategic_links import _link_integrity


def _pull_evidence(entry, partition, graph_row):
    """Use the exact sealed observation, not the mutable PR latest pointer."""
    work = entry["observation"]
    if entry["kind"] != "pull":
        return {"status": "not_applicable", "observation_id": None, "digest": None,
                "head": None, "base": None, "draft": None, "mergeability": "unknown", "blocker_count": 0, "blockers": []}
    result = {"status": "unknown", "observation_id": work["observation_id"], "digest": work["digest"],
              "head": None, "base": None, "draft": None, "mergeability": "unknown", "blocker_count": 0, "blockers": []}
    if work["observation_id"] is None:
        return result
    observation = PullObservation.objects.select_related("pull").filter(pk=work["observation_id"]).first()
    if observation is None:
        raise GovernanceConflict("Missing sealed pull observation.")
    payload = observation.payload
    if (observation.pull_id != entry["native_id"] or observation.pull.repository_id != entry["repository_id"]
            or payload["repository_id"] != partition["external_id"] or payload["id"] != observation.pull.external_id
            or payload["number"] != work["number"] or payload["state"] != work["state"]
            or digest(payload) != observation.digest or observation.digest != work["digest"]
            or validate(payload) != observation.source_time or observation.received_at > graph_row.created_at):
        raise GovernanceConflict("Sealed pull evidence integrity mismatch.")
    result.update(head=payload["head"], base=payload["base"],
                  draft=payload.get("draft"), mergeability=payload.get("mergeability", "unknown"))
    if work["conflict"] or observation.result != "current" or not partition["enabled"]:
        result["status"] = "unavailable"
    elif not graph_row.created_at - timedelta(minutes=15) <= observation.source_time <= graph_row.created_at:
        result["status"] = "stale"
    else:
        reasons = blockers(payload)
        if payload.get("draft") is True:
            reasons.append("native-draft")
        if payload.get("mergeability") == "conflicting":
            reasons.append("native-conflict")
        status = ("blocked" if reasons else "merge_review_candidate" if payload.get("draft") is False
                  and payload.get("mergeability") == "mergeable" else "checks_and_reviews_satisfied")
        result.update(status=status,
                      blocker_count=len(reasons), blockers=reasons[:10])
    return result


def candidates(*, actor, snapshot_id, offset=0, limit=20, through_id=0, native_scope=None):
    """Optional internal read-only scope applies before ranking and pagination."""
    _int(limit, maximum=20)
    with local_operation(actor=actor, operation="portfolio.candidates", resource="portfolio"):
        row, partitions, assessments = portfolio._load(snapshot_id)
        graph_row, nodes, edges = graph._load(row.graph_id)
        estimates = portfolio_effort.selected(row, through_id)
        # Parent identities are immutable. Only current, nonarchived strategic revisions
        # contribute to an investment association; historical links remain in the graph.
        current = {n["native_id"]: n for n in nodes if n["kind"] == "strategy"
                   and n["observation"]["current"] and n["observation"]["lifecycle"] != "archived"}
        by_item = {n["observation"]["item_id"]: pk for pk, n in current.items()}
        revisions = {r.pk: r for r in StrategicRevision.objects.filter(pk__in=current).select_related("item")}
        investment_by_item = {a["item_id"]: a for a in assessments if a["lifecycle"] != "archived"}
        associations = defaultdict(set)
        demand_refs = defaultdict(set)
        for pk, node in current.items():
            item = revisions[pk].item
            visited = set()
            investment = None
            while item and item.pk in by_item and item.pk not in visited:
                visited.add(item.pk)
                if item.pk in investment_by_item:
                    investment = item.pk
                    break
                parent = item.parent_id
                item = revisions[by_item[parent]].item if parent in by_item else None
            if investment is None:
                continue
            set_id = node["observation"].get("link_set_id")
            if set_id:
                link_set = StrategicLinkSet.objects.get(pk=set_id, revision_id=pk)
                links = _link_integrity(link_set)
                demand_ids = {link["target_id"] for link in links if link["kind"] == "demand"}
                for link in links:
                    if link["kind"] in ("issue", "pull"):
                        identity = (link["kind"], link["target_id"])
                        associations[identity].add(investment)
                        demand_refs[identity].update(demand_ids)
                    elif link["kind"] == "demand":
                        for issue_link in graph._bounded(IssueLink.objects.filter(demand_id=link["target_id"],
                                created_at__lte=graph_row.created_at).order_by("pk"), graph.MAX_EDGES):
                            identity = ("issue", issue_link.issue_id)
                            associations[identity].add(investment)
                            demand_refs[identity].add(link["target_id"])
        by_repo = {p["repository_id"]: p for p in partitions}
        work = graph._work_load(graph_row)
        if native_scope is not None:
            # Use the sealed work membership as a query bound; never accept a
            # scope as a different source of scores or native admission.
            allowed = {kind: set(query.filter(pk__in=graph_row.work.filter(kind=kind)
                       .values("native_id")).values_list("pk", flat=True))
                       for kind, query in native_scope.items()}
            work = [entry for entry in work if entry["native_id"] in allowed.get(entry["kind"], ())]
        paths = {}
        values = []
        for entry in work:
            observation = entry["observation"]
            if observation["state"] not in ("open", "unknown") and not observation["conflict"]:
                continue
            repository_id = entry["repository_id"]
            partition = by_repo[repository_id]
            if repository_id not in paths:
                reachable, _ = graph._paths(nodes, edges, f"repository:{repository_id}", "downstream",
                                            graph_row.created_at, graph_row.freshness_days)
                paths[repository_id] = [key for key, (strength, _) in sorted(reachable.items())
                                        if key != f"repository:{repository_id}" and key.startswith("repository:") and strength > 0]
            ids = sorted(associations[(entry["kind"], entry["native_id"])])
            scores = [portfolio._score(investment_by_item[pk], row.policy.document)["score_bp"] for pk in ids]
            known = [score for score in scores if score is not None]
            stale_issue = False
            if entry["kind"] == "issue":
                observed_at = datetime.fromisoformat(observation["observed_at"])
                stale_issue = not graph_row.created_at - timedelta(minutes=15) <= observed_at <= graph_row.created_at
            uncertain = (observation["conflict"] or observation["state"] == "unknown"
                         or not partition["enabled"] or stale_issue)
            estimate = estimates.get((entry["kind"], entry["native_id"]))
            readiness = estimate["readiness"] if estimate else "unknown"
            evidence = _pull_evidence(entry, partition, graph_row)
            action = ("investigate" if uncertain or evidence["status"] in ("unknown", "stale", "unavailable")
                      else "unblock" if readiness == "blocked" or evidence["status"] == "blocked"
                      else "review_merge" if evidence["status"] == "merge_review_candidate"
                      else "review_pull" if entry["kind"] == "pull"
                      else "implement_issue" if readiness == "ready"
                      else "investigate_or_implement_issue")
            affected = paths[repository_id]
            workspace = row.workspace_evidence
            demand_ids = demand_refs[(entry["kind"], entry["native_id"])]
            active = set(workspace.get("active_demand_ids", []))
            context = ("unknown" if not workspace or not demand_ids else
                       "existing_context" if active & demand_ids else
                       "capacity_exhausted" if workspace["available"] == 0 else "new_context")
            if action == "implement_issue" and context == "capacity_exhausted":
                action = "review_capacity"

            values.append({"kind": entry["kind"], "native_id": entry["native_id"], "repository_id": repository_id,
                "number": observation["number"], "action": action, "investment_ids": ids[:30],
                "investment_reference_count": len(ids), "investment_ids_truncated": len(ids) > 30,
                "score_bp": max(known) if known else None,
                "mandatory": any(investment_by_item[pk]["mandatory"] for pk in ids),
                "affected_repository_count": len(affected),
                "affected_repository_keys": affected[:10], "affected_keys_truncated": len(affected) > 10,
                "readiness": readiness, "issue_evidence": ("stale" if stale_issue else "observed_at_capture")
                if entry["kind"] == "issue" else "not_applicable", "pull_evidence": evidence, "estimate_id": estimate["estimate_id"] if estimate else None,
                "estimate_digest": estimate["digest"] if estimate else None,
                "dependency_coverage": partition["dependency_coverage"],
                "effort": estimate["effort_minutes"] if estimate else None,
                "capacity_context": context, "available_slots": workspace.get("available"),
                "other_active_contexts": len(active - demand_ids) if workspace and demand_ids else None,
                "switching_cost_minutes": None,
                "reason": "Shared native identity scored once using highest linked investment score",
                "counterargument": "Historical fixture evidence only; refresh native readiness and obtain approval before admission"})
        values.sort(key=lambda item: (not item["mandatory"], item["score_bp"] is None,
                    -(item["score_bp"] or 0), -item["affected_repository_count"],
                    {"existing_context": 0, "new_context": 1, "unknown": 2, "capacity_exhausted": 3}[item["capacity_context"]],
                    item["kind"], item["native_id"]))
        known_effort = sum(v["effort"] for v in values if v["effort"] is not None)
        unknown_effort = sum(v["effort"] is None for v in values)
        return {**portfolio._summary(row), "unique_candidate_count": len(values),
                "linked_investment_reference_count": sum(v["investment_reference_count"] for v in values),
                "effort_total": known_effort if not unknown_effort else None,
                "known_effort_minutes": known_effort, "unknown_effort_count": unknown_effort,
                "effort_unit": "minutes", "through_id": through_id, "interpretation": "advisory_only_not_work_admission",
                **graph._page(values, offset, limit)}
