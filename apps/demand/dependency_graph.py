"""Local fixture graph. No repository execution, network discovery or work admission."""

import hashlib
import re
from collections import deque
from datetime import datetime, timedelta
from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import GovernanceConflict, local_operation

from .models import (
    DependencyEdge, DependencyNode, DependencySnapshot, DependencyWork, Issue, PullRequest, ProductComponent,
    Repository, StrategicRevision,
)
from .products import _int
from .strategic_links import _link_integrity

MAX_NODES = 3000
MAX_EDGES = 10000
MAX_INPUT_EDGES = 2000
KINDS = ("manifest", "lockfile", "submodule", "import", "build", "runtime", "api",
         "schema", "deployment", "installation", "test", "ci", "business",
         "component_repository", "strategic_reference", "prerequisite")
COVERAGE = ("observed", "partial", "unsupported", "inaccessible", "stale", "missing", "archived")
SHA = re.compile(r"[0-9a-f]{40}")
KEY = re.compile(r"(repository|component|strategy):[1-9][0-9]{0,15}")


def _bounded(query, limit):
    rows = list(query[:limit + 1])
    if len(rows) > limit:
        raise ConfigurationError("Graph exceeds explicit snapshot budget; nothing omitted.")
    return rows


def _seal(domain, entries):
    """Length-independent canonical digest over ordered, individually bounded rows."""
    h = hashlib.sha256((domain + "\n").encode())
    for entry in entries:
        h.update((digest(entry) + "\n").encode())
    return h.hexdigest()


def _stamp(value):
    try:
        if type(value) is not str or not value.endswith("Z"):
            raise ValueError
        stamp = datetime.fromisoformat(value[:-1] + "+00:00")
        if stamp > timezone.now():
            raise ValueError
    except ValueError as exc:
        raise ConfigurationError("Invalid observation time.") from exc
    return value


def _text(value, maximum):
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise ConfigurationError("Invalid bounded graph evidence text.")
    return value


def _sha(value):
    if type(value) is not str or not SHA.fullmatch(value) or value == "0" * 40:
        raise ConfigurationError("Exact source commit required.")
    return value


def _coverage(values):
    if type(values) is not list or len(values) > MAX_NODES:
        raise ConfigurationError("Bounded repository coverage list required.")
    result = {}
    for value in values:
        if type(value) is not dict or value.keys() != {"repository_id", "status", "source_revision", "observed_at", "reason"}:
            raise ConfigurationError("Invalid coverage shape.")
        pk = _int(value["repository_id"])
        if pk in result or type(value["status"]) is not str or value["status"] not in COVERAGE:
            raise ConfigurationError("Duplicate or invalid repository coverage.")
        if value["status"] in ("observed", "partial") or value["source_revision"] is not None:
            _sha(value["source_revision"])
        _stamp(value["observed_at"])
        _text(value["reason"], 240)
        canonical_json(value)
        result[pk] = value
    return result


def _external_edges(values):
    if type(values) is not list or len(values) > MAX_INPUT_EDGES:
        raise ConfigurationError("Bounded fixture edge list required.")
    result = []
    for value in values:
        if type(value) is not dict or value.keys() != {"consumer", "supplier", "kind", "evidence"}:
            raise ConfigurationError("Invalid edge shape.")
        if any(type(value[k]) is not str or not KEY.fullmatch(value[k]) for k in ("consumer", "supplier")):
            raise ConfigurationError("Invalid native graph key.")
        if type(value["kind"]) is not str or value["kind"] not in KINDS[:-3]:
            raise ConfigurationError("Reserved or unknown dependency kind.")
        e = value["evidence"]
        if type(e) is not dict or e.keys() != {"source", "source_revision", "version_constraint", "scope", "observed_at", "locator", "confidence"}:
            raise ConfigurationError("Invalid dependency evidence shape.")
        if type(e["source"]) is not str or e["source"] not in ("fixture_declaration", "fixture_inference", "owner_assertion"):
            raise ConfigurationError("Only explicit fixture or owner assertions supported.")
        if e["confidence"] not in ("declared", "inferred", "owner_confirmed"):
            raise ConfigurationError("Unknown confidence.")
        if {"fixture_declaration": "declared", "fixture_inference": "inferred",
                "owner_assertion": "owner_confirmed"}[e["source"]] != e["confidence"]:
            raise ConfigurationError("Source and confidence conflict.")
        if e["source_revision"] is not None or e["source"] != "owner_assertion":
            _sha(e["source_revision"])
        for key in ("scope", "locator", "version_constraint"):
            _text(e[key], 240)
        _stamp(e["observed_at"])
        canonical_json(value)
        result.append(value)
    return result


def _node(key, kind, native_id, observation):
    return {"key": key, "kind": kind, "native_id": native_id, "observation": observation}


def inspection_allowed(repo):
    """Inventory visibility never grants operational admission."""
    return repo.enabled or (repo.provider == "github-inventory-v1" and repo.status == "inventory-only")


def _collect(coverage, explicit):
    nodes = {}
    edges = []
    repositories = _bounded(Repository.objects.order_by("pk"), MAX_NODES)
    if set(coverage) - {r.pk for r in repositories}:
        raise ConfigurationError("Coverage names an unknown repository.")
    for row in repositories:
        key = f"repository:{row.pk}"
        observed = coverage.get(row.pk)
        nodes[key] = _node(key, "repository", row.pk, {
            "name": row.name, "provider": row.provider, "external_id": row.external_id,
            "enabled": row.enabled, "registry_status": row.status,
            "coverage": observed["status"] if observed and inspection_allowed(row) else
                        "unknown" if inspection_allowed(row) else "disabled",
            "extraction": observed,
        })
    components = _bounded(ProductComponent.objects.select_related("revision__product").order_by("pk"), MAX_NODES)
    for row in components:
        key = f"component:{row.pk}"
        latest = row.revision.product.revisions.order_by("-number").values_list("pk", flat=True).first()
        nodes[key] = _node(key, "component", row.pk, {"product_revision_id": row.revision_id,
                    "product_id": row.revision.product_id, "name": row.key, "current": latest == row.revision_id})
        edges.append({"consumer": key, "supplier": f"repository:{row.repository_id}", "kind": "component_repository",
                      "evidence": {"source": "native_component", "product_revision_id": row.revision_id}})
    revisions = _bounded(StrategicRevision.objects.select_related("item").order_by("pk"), MAX_NODES)
    for row in revisions:
        key = f"strategy:{row.pk}"
        latest = row.item.revisions.order_by("-number").values_list("pk", flat=True).first()
        link_set = row.link_sets.order_by("-number").first()
        nodes[key] = _node(key, "strategy", row.pk, {"item_id": row.item_id, "name": row.item.key,
                    "strategic_kind": row.item.kind, "revision": row.number, "lifecycle": row.lifecycle,
                    "current": latest == row.pk, "links_reviewed": link_set is not None,
                    "link_set_id": link_set.pk if link_set else None,
                    "parent_item_id": row.item.parent_id,
                    "product_revision_ids": list(row.product_links.order_by("product_revision_id").values_list("product_revision_id", flat=True))})
        if link_set:
            for link in _link_integrity(link_set):
                kind = link["kind"]
                if kind in ("repository", "component", "prerequisite"):
                    prefix = "strategy" if kind == "prerequisite" else kind
                    edges.append({"consumer": key, "supplier": f"{prefix}:{link['target_id']}",
                                  "kind": "prerequisite" if kind == "prerequisite" else "strategic_reference",
                                  "evidence": {"source": "native_reviewed_link", "link_set_id": link_set.pk,
                                               "link_digest": link_set.digest}})
    if len(nodes) > MAX_NODES:
        raise ConfigurationError("Graph node budget exceeded; nothing omitted.")
    for edge in explicit:
        if edge["consumer"] not in nodes or edge["supplier"] not in nodes:
            raise ConfigurationError("Dependency endpoint outside local census.")
        e = edge["evidence"]
        if e["source"] != "owner_assertion":
            node = nodes[edge["consumer"]]
            extraction = node["observation"].get("extraction")
            if (not extraction or extraction["status"] not in ("observed", "partial", "stale")
                    or extraction["source_revision"] != e["source_revision"]):
                raise ConfigurationError("Fixture dependency lacks exact consumer extraction revision.")
        edges.append(edge)
    if len(edges) > MAX_EDGES:
        raise ConfigurationError("Graph edge budget exceeded; nothing omitted.")
    ordered_nodes = [nodes[k] for k in sorted(nodes)]
    ordered_edges = sorted(edges, key=lambda e: (e["consumer"], e["supplier"], e["kind"], digest(e)))
    if len({digest(e) for e in ordered_edges}) != len(ordered_edges):
        raise ConfigurationError("Duplicate graph evidence.")
    return ordered_nodes, ordered_edges


def _work_rows():
    """Preserve local registry membership and exact observation pointers, not live truth."""
    rows = []
    for item in _bounded(Issue.objects.order_by("pk"), MAX_EDGES):
        rows.append({"repository_id": item.repository_id, "kind": "issue", "native_id": item.pk,
                     "observation": {"number": item.number, "external_id": item.external_id, "provider": item.provider,
                                     "state": item.state, "conflict": item.conflict,
                                     "digest": item.payload_digest, "observed_at": item.observed_at.isoformat()}})
    for item in _bounded(PullRequest.objects.select_related("latest", "repository").order_by("pk"), MAX_EDGES):
        observation = item.latest
        rows.append({"repository_id": item.repository_id, "kind": "pull", "native_id": item.pk,
                     "observation": {"number": item.number, "external_id": item.external_id, "provider": item.repository.provider,
                                     "state": observation.payload["state"] if observation else "unknown",
                                     "conflict": item.conflict, "observation_id": item.latest_id,
                                     "digest": observation.digest if observation else None}})
    if len(rows) > MAX_EDGES:
        raise ConfigurationError("Native work membership budget exceeded; nothing omitted.")
    return rows


def _work_load(row):
    rows = []
    for work in _bounded(row.work.order_by("kind", "native_id"), MAX_EDGES):
        entry = {"repository_id": work.repository_id, "kind": work.kind, "native_id": work.native_id,
                 "observation": work.observation}
        if digest(entry) != work.digest:
            raise GovernanceConflict("Graph work membership integrity mismatch.")
        rows.append(entry)
    if len(rows) != row.work_count:
        raise GovernanceConflict("Graph work membership count mismatch.")
    return rows


def _snapshot_seal(row_version, freshness_days, nodes, edges, work):
    if row_version == 1:
        if work or freshness_days != 7:
            raise GovernanceConflict("Invalid legacy graph metadata.")
        return _seal("dependency-snapshot-v1", nodes + edges)
    if row_version != 2:
        raise GovernanceConflict("Unknown graph seal version.")
    return _seal("dependency-snapshot-v2", [{"freshness_days": freshness_days}] + nodes + edges + work)


def _summary(row):
    return {"snapshot_id": row.pk, "number": row.number, "digest": row.digest,
            "node_count": row.node_count, "edge_count": row.edge_count,
            "scope": "local_registry_all_retained_revisions", "global_census_verified": False,
            "work_count": row.work_count, "work_membership_sealed": row.seal_version == 2,
            "freshness_days": row.freshness_days}


def capture(*, actor, expected_number, command_id, coverage, edges, freshness_days=7):
    """Atomically seal a complete bounded local snapshot, with exact replay fencing."""
    _int(expected_number, minimum=0, maximum=2**31-2)
    _int(freshness_days, maximum=365)
    if type(command_id) is not UUID:
        raise ConfigurationError("Exact command UUID required.")
    observed = _coverage(coverage)
    explicit = _external_edges(edges)
    fingerprint = _seal("dependency-request-v1", [{"expected_number": expected_number, "freshness_days": freshness_days}]
                        + [observed[k] for k in sorted(observed)]
                        + sorted(explicit, key=digest))
    with local_operation(actor=actor, operation="dependency.capture", resource="dependency:graph") as auth:
        prior = DependencySnapshot.objects.filter(command_id=command_id).first()
        if prior:
            accepted_digest = fingerprint
            if prior.seal_version == 1 and freshness_days == 7:
                accepted_digest = _seal("dependency-request-v1", [{"expected_number": expected_number}]
                                        + [observed[k] for k in sorted(observed)] + sorted(explicit, key=digest))
            if prior.request_digest != accepted_digest or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Graph command identity conflicts.")
            _load(prior.pk)
            return _summary(prior)
        previous = DependencySnapshot.objects.order_by("-number").first()
        if expected_number != (previous.number if previous else 0):
            raise GovernanceConflict("Graph snapshot number changed.")
        nodes, graph_edges = _collect(observed, explicit)
        work = _work_rows()
        sealed = _snapshot_seal(2, freshness_days, nodes, graph_edges, work)
        row = DependencySnapshot.objects.create(number=expected_number+1, command_id=command_id,
            request_digest=fingerprint, digest=sealed, node_count=len(nodes), edge_count=len(graph_edges),
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
            work_count=len(work), seal_version=2, freshness_days=freshness_days)
        ids = {}
        for node in nodes:
            field = {"repository": "repository_id", "component": "component_id", "strategy": "strategic_revision_id"}[node["kind"]]
            ids[node["key"]] = DependencyNode.objects.create(snapshot=row, key=node["key"], kind=node["kind"],
                observation=node["observation"], digest=digest(node), **{field: node["native_id"]}).pk
        for edge in graph_edges:
            DependencyEdge.objects.create(snapshot=row, consumer_id=ids[edge["consumer"]], supplier_id=ids[edge["supplier"]],
                kind=edge["kind"], evidence=edge["evidence"], digest=digest(edge))
        for entry in work:
            DependencyWork.objects.create(snapshot=row, **entry, digest=digest(entry),
                                          **{entry["kind"] + "_id": entry["native_id"]})
        return _summary(row)


def _load(snapshot_id):
    _int(snapshot_id)
    row = DependencySnapshot.objects.filter(pk=snapshot_id).first()
    if row is None:
        raise ConfigurationError("Unknown graph snapshot.")
    nodes = []
    for n in _bounded(row.nodes.order_by("key"), MAX_NODES):
        pk = {"repository": n.repository_id, "component": n.component_id, "strategy": n.strategic_revision_id}[n.kind]
        item = _node(n.key, n.kind, pk, n.observation)
        if n.key != f"{n.kind}:{pk}" or digest(item) != n.digest:
            raise GovernanceConflict("Graph node integrity mismatch.")
        nodes.append(item)
    edges = []
    for e in _bounded(row.edges.select_related("consumer", "supplier").order_by("consumer__key", "supplier__key", "kind", "digest"), MAX_EDGES):
        item = {"consumer": e.consumer.key, "supplier": e.supplier.key, "kind": e.kind, "evidence": e.evidence}
        if e.consumer.snapshot_id != row.pk or e.supplier.snapshot_id != row.pk or digest(item) != e.digest:
            raise GovernanceConflict("Graph edge integrity mismatch.")
        edges.append(item)
    if len(nodes) != row.node_count or len(edges) != row.edge_count or _snapshot_seal(row.seal_version, row.freshness_days, nodes, edges, _work_load(row)) != row.digest:
        raise GovernanceConflict("Graph snapshot seal mismatch.")
    return row, nodes, edges


def _page(values, offset, limit):
    _int(offset, minimum=0)
    _int(limit, maximum=100)
    return {"items": values[offset:offset+limit], "total": len(values),
            "next_cursor": offset+limit if offset+limit < len(values) else None}


def inspect(*, actor, snapshot_id, section, offset=0, limit=50):
    """Complete deterministic pages of immutable snapshots."""
    with local_operation(actor=actor, operation="dependency.inspect", resource="dependency:graph"):
        row, nodes, edges = _load(snapshot_id)
        if section not in ("nodes", "edges", "coverage", "work"):
            raise ConfigurationError("Unknown graph section.")
        values = nodes if section == "nodes" else edges if section == "edges" else [n for n in nodes if n["kind"] == "repository"]
        if section == "work":
            values = _work_load(row)
        return {**_summary(row), "section": section, **_page(values, offset, limit)}


def _adjacency(nodes, edges):
    forward = {n["key"]: set() for n in nodes}
    reverse = {key: set() for key in forward}
    for e in edges:
        forward[e["consumer"]].add(e["supplier"])
        reverse[e["supplier"]].add(e["consumer"])
    return forward, reverse


def _scc(forward, reverse):
    """Iterative Kosaraju, including self loops; deterministic component members."""
    seen, finished = set(), []
    for root in sorted(forward):
        stack = [(root, False)]
        while stack:
            key, closing = stack.pop()
            if closing:
                finished.append(key)
            elif key not in seen:
                seen.add(key)
                stack.append((key, True))
                stack.extend((n, False) for n in sorted(forward[key], reverse=True) if n not in seen)
    seen, groups = set(), []
    for root in reversed(finished):
        if root in seen:
            continue
        group, stack = [], [root]
        seen.add(root)
        while stack:
            key = stack.pop()
            group.append(key)
            for n in reverse[key] - seen:
                seen.add(n)
                stack.append(n)
        if len(group) > 1 or root in forward[root]:
            groups.append(sorted(group))
    return sorted(groups)


def impact(*, actor, snapshot_id, root, direction, offset=0, limit=50):
    """Upstream suppliers or downstream consumers; inferred paths are not blockers."""
    if direction not in ("upstream", "downstream"):
        raise ConfigurationError("Unknown impact direction.")
    with local_operation(actor=actor, operation="dependency.impact", resource="dependency:graph"):
        row, nodes, edges = _load(snapshot_id)
        forward, reverse = _adjacency(nodes, edges)
        if type(root) is not str or root not in forward:
            raise ConfigurationError("Unknown graph node.")
        adjacency = forward if direction == "upstream" else reverse
        distance, queue = {root: 0}, deque([root])
        while queue:
            key = queue.popleft()
            for neighbor in sorted(adjacency[key]):
                if neighbor not in distance:
                    distance[neighbor] = distance[key]+1
                    queue.append(neighbor)
        values = [{"key": key, "distance": distance[key]} for key in sorted(distance, key=lambda k: (distance[k], k)) if key != root]
        return {**_summary(row), "root": root, "direction": direction,
                "interpretation": "potential_impact_not_admission", **_page(values, offset, limit)}


def cycles(*, actor, snapshot_id, offset=0, limit=20):
    """Page cyclic members rather than returning unbounded nested components."""
    with local_operation(actor=actor, operation="dependency.cycles", resource="dependency:graph"):
        row, nodes, edges = _load(snapshot_id)
        groups = _scc(*_adjacency(nodes, edges))
        values = [{"component": group[0], "key": key, "size": len(group)} for group in groups for key in group]
        return {**_summary(row), "cyclic_component_count": len(groups), **_page(values, offset, limit)}


def list_snapshots(*, actor, after_id=0, limit=50):
    """List sealed snapshots, newest information is never implied by a historical ID."""
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="dependency.list", resource="dependency:graph"):
        rows = list(DependencySnapshot.objects.filter(pk__gt=after_id).order_by("pk")[:limit+1])
        return {"snapshots": [_summary(row) for row in rows[:limit]],
                "next_cursor": rows[limit-1].pk if len(rows) > limit else None}


def incremental(*, actor, base_snapshot_id, command_id, coverage, edges, freshness_days=None):
    """Replace explicit consumer partitions; reuse unchanged evidence with original timestamps."""
    observed = _coverage(coverage)
    explicit = _external_edges(edges)
    changed = {f"repository:{pk}" for pk in observed}
    if not changed or any(e["consumer"] not in changed for e in explicit):
        raise ConfigurationError("Incremental updates require explicit changed repository partitions.")
    with local_operation(actor=actor, operation="dependency.incremental", resource="dependency:graph"):
        base, nodes, old_edges = _load(base_snapshot_id)
        retained = [n["observation"]["extraction"] for n in nodes if n["kind"] == "repository"
                    and n["key"] not in changed and n["observation"]["extraction"] is not None]
        inherited = [e for e in old_edges if e["kind"] not in KINDS[-3:] and e["consumer"] not in changed]
        # Native links are regenerated, not carried over from old snapshots.
        return capture(actor=actor, expected_number=base.number, command_id=command_id,
                       coverage=retained + list(observed.values()), edges=inherited + explicit,
                       freshness_days=base.freshness_days if freshness_days is None else freshness_days)


def _strength(edge, nodes, now, freshness_days=7):
    evidence = edge["evidence"]
    if evidence["source"] in ("native_component", "native_reviewed_link"):
        return 3
    score = {"owner_confirmed": 3, "declared": 2, "inferred": 1}[evidence["confidence"]]
    stamp = datetime.fromisoformat(evidence["observed_at"][:-1] + "+00:00")
    observation = nodes[edge["consumer"]]["observation"]
    extraction = observation.get("extraction")
    if (now - stamp > timedelta(days=freshness_days) or (extraction and
            (extraction["status"] not in ("observed", "partial") or
             now - datetime.fromisoformat(extraction["observed_at"][:-1] + "+00:00") > timedelta(days=freshness_days)))
            or (observation.get("enabled") is False and not (
                observation.get("provider") == "github-inventory-v1"
                and observation.get("registry_status") == "inventory-only"
                and observation.get("coverage") in ("observed", "partial")))):
        return 0
    return score


def _paths(nodes, edges, root, direction, now, freshness_days=7):
    if direction not in ("upstream", "downstream"):
        raise ConfigurationError("Unknown impact direction.")
    by_key = {n["key"]: n for n in nodes}
    if type(root) is not str or root not in by_key:
        raise ConfigurationError("Unknown graph node.")
    adjacency = {key: [] for key in by_key}
    for edge in edges:
        a, b = edge["consumer"], edge["supplier"]
        if direction == "downstream":
            a, b = b, a
        adjacency[a].append((b, _strength(edge, by_key, now, freshness_days), digest(edge)))
    # Four threshold BFS passes: strongest bottleneck first, then shortest
    # distance within that threshold. We do not discard shorter weak prefixes.
    best, previous = {root: (3, 0)}, {}
    for threshold in (3, 2, 1, 0):
        distance, queue = {root: 0}, deque([root])
        while queue:
            key = queue.popleft()
            for next_key, strength, edge_digest in sorted(adjacency[key]):
                if strength < threshold or next_key in distance:
                    continue
                distance[next_key] = distance[key] + 1
                queue.append(next_key)
                if next_key not in best:
                    best[next_key] = (threshold, distance[next_key])
                    previous[next_key] = (key, edge_digest)
    return best, previous


def _coverage_at(node, now, freshness_days):
    observation = node["observation"]
    if node["kind"] != "repository":
        return "native_reference"
    status = observation["coverage"]
    extraction = observation.get("extraction")
    if status in ("observed", "partial") and extraction:
        stamp = datetime.fromisoformat(extraction["observed_at"][:-1] + "+00:00")
        if now - stamp > timedelta(days=freshness_days):
            return "stale"
    return status


def confidence_impact(*, actor, snapshot_id, root, direction, offset=0, limit=50):
    """Reproducible paths assessed at snapshot creation, not refreshed by reuse."""
    with local_operation(actor=actor, operation="dependency.confidence_impact", resource="dependency:graph"):
        row, nodes, edges = _load(snapshot_id)
        best, previous = _paths(nodes, edges, root, direction, row.created_at, row.freshness_days)
        by_key = {node["key"]: node for node in nodes}
        values = [{"key": key, "distance": best[key][1],
                   "coverage": _coverage_at(by_key[key], row.created_at, row.freshness_days),
                   "confidence": ("stale_or_unavailable", "inferred", "declared", "owner_or_native")[best[key][0]],
                   "via": previous[key][0], "edge_digest": previous[key][1]}
                  for key in sorted(previous, key=lambda k: (-best[k][0], best[k][1], k))]
        return {**_summary(row), "root": root, "direction": direction,
                "as_of": row.created_at.isoformat(), "interpretation": "potential_impact_not_admission",
                "root_coverage": _coverage_at(by_key[root], row.created_at, row.freshness_days),
                "coverage_gaps": sum(n["kind"] == "repository" and _coverage_at(n, row.created_at, row.freshness_days) != "observed" for n in nodes),
                **_page(values, offset, limit)}


def affected(*, actor, snapshot_id, root, offset=0, limit=50):
    """Potential associated retained work, not claims of current state or publication."""
    from .models import ReleaseArtifact, StrategicLinkSet
    with local_operation(actor=actor, operation="dependency.affected", resource="dependency:graph"):
        row, nodes, edges = _load(snapshot_id)
        best, _ = _paths(nodes, edges, root, "downstream", row.created_at, row.freshness_days)
        references = set()
        components = []
        for node in nodes:
            if node["key"] not in best:
                continue
            if node["kind"] == "component":
                components.append(node["native_id"])
            elif node["kind"] == "strategy":
                set_id = node["observation"].get("link_set_id")
                if set_id is None:
                    continue
                link_set = StrategicLinkSet.objects.get(pk=set_id)
                if link_set.revision_id != node["native_id"]:
                    raise GovernanceConflict("Graph strategic link identity mismatch.")
                for link in _link_integrity(link_set):
                    references.add((link["kind"], link["target_id"]))
        for work in _work_load(row):
            if f"repository:{work['repository_id']}" in best:
                references.add((work["kind"], work["native_id"]))
        # Releases and artifacts are immutable declarations; select only those existing at capture.
        artifacts = _bounded(ReleaseArtifact.objects.filter(component_id__in=components,
                     release__created_at__lte=row.created_at).order_by("pk"), MAX_EDGES)
        for artifact in artifacts:
            references.add(("artifact", artifact.pk))
            references.add(("release", artifact.release_id))
        if len(references) > MAX_EDGES:
            raise ConfigurationError("Affected reference budget exceeded; nothing omitted.")
        return {**_summary(row), "root": root, "association_scope": "sealed_local_work_strategic_links_and_release_declarations" if row.seal_version == 2 else "legacy_strategic_links_and_release_declarations",
                **_page([{"kind": kind, "target_id": pk} for kind, pk in sorted(references)], offset, limit)}
