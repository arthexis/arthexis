"""Read-only next-work suggestions derived from sealed graph evidence."""

from collections import defaultdict

from apps.governance.services import local_operation

from . import dependency_graph as graph, portfolio, portfolio_effort
from .models import StrategicLinkSet, StrategicRevision
from .products import _int
from .strategic_links import _link_integrity


def candidates(*, actor, snapshot_id, offset=0, limit=20, through_id=0):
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
                for link in _link_integrity(link_set):
                    if link["kind"] in ("issue", "pull"):
                        associations[(link["kind"], link["target_id"])].add(investment)
        by_repo = {p["repository_id"]: p for p in partitions}
        work = graph._work_load(graph_row)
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
            uncertain = observation["conflict"] or observation["state"] == "unknown" or not partition["enabled"]
            estimate = estimates.get((entry["kind"], entry["native_id"]))
            readiness = estimate["readiness"] if estimate else "unknown"
            action = ("investigate" if uncertain else "unblock" if readiness == "blocked"
                      else "review_pull" if entry["kind"] == "pull"
                      else "implement_issue" if readiness == "ready"
                      else "investigate_or_implement_issue")
            affected = paths[repository_id]
            values.append({"kind": entry["kind"], "native_id": entry["native_id"], "repository_id": repository_id,
                "number": observation["number"], "action": action, "investment_ids": ids[:30],
                "investment_reference_count": len(ids), "investment_ids_truncated": len(ids) > 30,
                "score_bp": max(known) if known else None,
                "mandatory": any(investment_by_item[pk]["mandatory"] for pk in ids),
                "affected_repository_count": len(affected),
                "affected_repository_keys": affected[:10], "affected_keys_truncated": len(affected) > 10,
                "readiness": readiness, "estimate_id": estimate["estimate_id"] if estimate else None,
                "estimate_digest": estimate["digest"] if estimate else None,
                "dependency_coverage": partition["dependency_coverage"],
                "effort": estimate["effort_minutes"] if estimate else None,
                "reason": "Shared native identity scored once using highest linked investment score",
                "counterargument": "No complete live coverage or execution readiness proof"})
        values.sort(key=lambda item: (not item["mandatory"], item["score_bp"] is None,
                    -(item["score_bp"] or 0), -item["affected_repository_count"], item["kind"], item["native_id"]))
        known_effort = sum(v["effort"] for v in values if v["effort"] is not None)
        unknown_effort = sum(v["effort"] is None for v in values)
        return {**portfolio._summary(row), "unique_candidate_count": len(values),
                "linked_investment_reference_count": sum(v["investment_reference_count"] for v in values),
                "effort_total": known_effort if not unknown_effort else None,
                "known_effort_minutes": known_effort, "unknown_effort_count": unknown_effort,
                "effort_unit": "minutes", "through_id": through_id, "interpretation": "advisory_only_not_work_admission",
                **graph._page(values, offset, limit)}
