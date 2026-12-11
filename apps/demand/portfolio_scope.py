"""Bounded advisory drilldowns over exact retained snapshot identities."""

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph, portfolio
from .models import IssueLink, StrategicLinkSet
from .products import _int
from .strategic_links import _link_integrity


def _scope(row, item_id):
    graph_row, nodes, _ = graph._load(row.graph_id)
    strategies = {n["observation"]["item_id"]: n for n in nodes
                  if n["kind"] == "strategy" and n["observation"]["current"]}
    root = strategies.get(item_id)
    if root is None:
        raise ConfigurationError("Unknown strategic identity in snapshot.")
    if any("parent_item_id" not in n["observation"] for n in strategies.values()):
        raise ConfigurationError("Historical graph lacks sealed hierarchy membership.")
    selected = {item_id}
    while True:
        children = {pk for pk, n in strategies.items() if n["observation"]["parent_item_id"] in selected}
        if children <= selected:
            break
        selected |= children
    refs = set()
    parent = root["observation"]["parent_item_id"]
    if parent is not None and parent in strategies:
        refs.add(("initiative" if root["observation"]["strategic_kind"] == "investment" else
                  strategies[parent]["observation"]["strategic_kind"], strategies[parent]["native_id"], root["native_id"]))
    for pk in sorted(selected):
        node = strategies[pk]
        obs = node["observation"]
        revision_id = node["native_id"]
        refs.add((obs["strategic_kind"], revision_id, revision_id))
        for product in obs["product_revision_ids"]:
            refs.add(("product_revision", product, revision_id))
            for component in nodes:
                if component["kind"] == "component" and component["observation"]["product_revision_id"] == product:
                    refs.add(("component", component["native_id"], revision_id))
        if obs["link_set_id"] is not None:
            links = StrategicLinkSet.objects.get(pk=obs["link_set_id"], revision_id=revision_id)
            for link in _link_integrity(links):
                refs.add((link["kind"], link["target_id"], revision_id))
                if link["kind"] == "demand":
                    # Native request issue links are immutable and timestamped.
                    for issue in graph._bounded(IssueLink.objects.filter(demand_id=link["target_id"],
                            created_at__lte=graph_row.created_at).order_by("pk"), graph.MAX_EDGES):
                        refs.add(("issue", issue.issue_id, revision_id))
        if len(refs) > graph.MAX_EDGES:
            raise ConfigurationError("Drilldown budget exceeded; no partial result.")
    work = {(w["kind"], w["native_id"]): w["repository_id"] for w in graph._work_load(graph_row)}
    components = {n["native_id"]: n for n in nodes if n["kind"] == "component"}
    _, _, edges = graph._load(row.graph_id)
    for kind, pk, revision in list(refs):
        if (kind, pk) in work:
            refs.add(("repository", work[(kind, pk)], revision))
        elif kind == "component" and pk in components:
            for edge in edges:
                if edge["consumer"] == f"component:{pk}" and edge["kind"] == "component_repository":
                    refs.add(("repository", int(edge["supplier"].split(":")[1]), revision))
    if len(refs) > graph.MAX_EDGES:
        raise ConfigurationError("Drilldown budget exceeded; no partial result.")
    return [{"kind": kind, "target_id": pk, "strategic_revision_id": revision}
            for kind, pk, revision in sorted(refs)]


def drilldown(*, actor, snapshot_id, item_id, offset=0, limit=30):
    _int(item_id)
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="portfolio.scope.drilldown", resource="portfolio"):
        row, _, _ = portfolio._load(snapshot_id)
        refs = _scope(row, item_id)
        return {"snapshot_id": row.pk, "snapshot_digest": row.digest, "item_id": item_id,
                "scope_digest": graph._seal("portfolio-drilldown-v1", refs),
                **graph._page(refs, offset, limit)}


def capacity(*, actor, snapshot_id, item_id):
    _int(item_id)
    with local_operation(actor=actor, operation="portfolio.scope.capacity", resource="portfolio"):
        row, _, _ = portfolio._load(snapshot_id)
        refs = _scope(row, item_id)
        demands = {r["target_id"] for r in refs if r["kind"] == "demand"}
        evidence = row.workspace_evidence
        active = set(evidence.get("active_demand_ids", []))
        return {"snapshot_id": row.pk, "item_id": item_id, "snapshot_digest": row.digest,
                "workspace_evidence": evidence, "workspace_digest": digest(evidence) if evidence else None,
                "linked_active_count": len(active & demands) if evidence else None,
                "other_active_count": len(active - demands) if evidence else None,
                "switching_cost_minutes": None,
                "interpretation": "observed_procedural_slots_and_context_exposure_not_time_or_provider_admission"}


def compare(*, actor, before_id, after_id, section, offset=0, limit=30):
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="portfolio.scope.compare", resource="portfolio"):
        before, old_repos, old_items = portfolio._load(before_id)
        after, new_repos, new_items = portfolio._load(after_id)
        if before.number >= after.number:
            raise ConfigurationError("Chronological snapshot comparison required.")
        if section == "repositories":
            left = {(p["provider"], p["external_id"]): p for p in old_repos}
            right = {(p["provider"], p["external_id"]): p for p in new_repos}
        elif section == "investments":
            left = {("", p["item_id"]): {**p, **portfolio._score(p, before.policy.document)} for p in old_items}
            right = {("", p["item_id"]): {**p, **portfolio._score(p, after.policy.document)} for p in new_items}
        else:
            raise ConfigurationError("Unknown comparison section.")
        values = []
        for key in sorted(left.keys() | right.keys()):
            a, b = left.get(key), right.get(key)
            values.append({"provider": key[0], "identity": key[1],
                           "status": "added" if a is None else "removed" if b is None else
                           "unchanged" if a == b else "changed",
                           "before_digest": digest(a) if a is not None else None,
                           "after_digest": digest(b) if b is not None else None,
                           "before_score_bp": a.get("score_bp") if a else None,
                           "after_score_bp": b.get("score_bp") if b else None,
                           "before_coverage": a.get("dependency_coverage") if a else None,
                           "after_coverage": b.get("dependency_coverage") if b else None})
        return {"before_id": before.pk, "after_id": after.pk, "before_digest": before.digest,
                "after_digest": after.digest, "policy_changed": before.policy_id != after.policy_id,
                "section": section, **graph._page(values, offset, limit)}
