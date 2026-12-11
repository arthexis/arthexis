"""Advisory portfolio foundation over immutable local dependency snapshots."""

from collections import defaultdict
from uuid import UUID

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph
from .models import PortfolioAssessment, PortfolioPartition, PortfolioPolicy, PortfolioSnapshot, Reservation, WorkspacePolicy, WorkspaceEvent
from .products import _int

FACTORS = ("value", "urgency", "risk_reduction", "dependency_leverage", "effort",
           "readiness", "capacity", "switching_cost")
COSTS = ("effort", "switching_cost")


def _command(value):
    if type(value) is not UUID:
        raise ConfigurationError("Exact command UUID required.")


def _policy(document):
    if type(document) is not dict or not {"weights", "x_axis", "y_axis"} <= document.keys() or not document.keys() <= {"weights", "x_axis", "y_axis", "visual", "regions"}:
        raise ConfigurationError("Explicit scoring policy required.")
    weights = document["weights"]
    if type(weights) is not dict or weights.keys() != set(FACTORS):
        raise ConfigurationError("All scoring weights must be explicit.")
    for value in weights.values():
        _int(value, minimum=0, maximum=100)
    if sum(weights.values()) != 100:
        raise ConfigurationError("Weights must sum to 100.")
    if (document["x_axis"] not in FACTORS or document["y_axis"] not in FACTORS
            or document["x_axis"] == document["y_axis"]):
        raise ConfigurationError("Distinct known map axes required.")
    if "visual" in document:
        visual = document["visual"]
        if (type(visual) is not dict or visual.keys() != {"size", "color", "shape"}
                or visual["size"] not in ("equal", *FACTORS)
                or visual["color"] not in ("mandatory", "lifecycle", "score")
                or visual["shape"] not in ("equal", "mandatory", "assessment")):
            raise ConfigurationError("Invalid map visual policy.")
    if "regions" in document:
        regions = document["regions"]
        if type(regions) is not dict or regions.keys() != {"x_split", "y_split", "labels"}:
            raise ConfigurationError("Invalid spatial grouping policy.")
        for key in ("x_split", "y_split"):
            _int(regions[key], minimum=1, maximum=99)
        labels = regions["labels"]
        if type(labels) is not list or len(labels) != 4:
            raise ConfigurationError("Four explicit spatial region labels required.")
        for label in labels:
            graph._text(label, 40)
    return document


def map_region(entry, policy):
    if entry["x"] is None or entry["y"] is None:
        return None
    regions = policy.get("regions", {"x_split": 50, "y_split": 50,
        "labels": ["Low X / low Y", "High X / low Y", "Low X / high Y", "High X / high Y"]})
    index = int(entry["x"] >= regions["x_split"]) + 2 * int(entry["y"] >= regions["y_split"])
    return regions["labels"][index]


def visual_style(entry, policy):
    visual = policy.get("visual", {"size": "equal", "color": "mandatory", "shape": "equal"})
    size = entry["factors"].get(visual["size"]) if visual["size"] != "equal" else None
    radius = 8 if size is None else 5 + size * 15 // 100
    color = "#417690"
    if visual["color"] == "mandatory":
        color = "#b47710" if entry["mandatory"] else color
    elif visual["color"] == "lifecycle":
        color = {"planned": "#417690", "in_progress": "#688c50", "archived": "#777777"}[entry["lifecycle"]]
    elif visual["color"] == "score":
        score = entry["score_bp"]
        color = "#777777" if score is None else "#688c50" if score >= 7000 else "#b47710" if score >= 4000 else "#417690"
    square = (visual["shape"] == "mandatory" and entry["mandatory"]
              or visual["shape"] == "assessment" and not entry["assessed"])
    return {"radius": radius, "color": color, "square": square,
            "size_unknown": visual["size"] != "equal" and size is None}


def _policy_view(row):
    if digest(_policy(row.document)) != row.digest:
        raise GovernanceConflict("Portfolio policy integrity mismatch.")
    return {"policy_id": row.pk, "number": row.number, "digest": row.digest,
            "document": row.document}


def revise_policy(*, actor, expected_number, command_id, document):
    _command(command_id)
    _int(expected_number, minimum=0, maximum=2**31-2)
    fingerprint = digest({"expected_number": expected_number, "policy": _policy(document)})
    with local_operation(actor=actor, operation="portfolio.policy.revise", resource="portfolio") as auth:
        prior = PortfolioPolicy.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.request_digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Portfolio policy command conflicts.")
            return _policy_view(prior)
        latest = PortfolioPolicy.objects.order_by("-number").first()
        if expected_number != (latest.number if latest else 0):
            raise GovernanceConflict("Portfolio policy changed.")
        return _policy_view(PortfolioPolicy.objects.create(
            number=expected_number+1, document=document, digest=digest(document),
            command_id=command_id, request_digest=fingerprint,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch))


def _assessments(values):
    if type(values) is not list or len(values) > graph.MAX_NODES:
        raise ConfigurationError("Bounded investment assessments required.")
    result = {}
    for entry in values:
        if type(entry) is not dict or entry.keys() != {"revision_id", "factors", "mandatory", "reason"}:
            raise ConfigurationError("Invalid investment assessment.")
        pk = _int(entry["revision_id"])
        factors = entry["factors"]
        if (pk in result or type(factors) is not dict or factors.keys() != set(FACTORS)
                or type(entry["mandatory"]) is not bool):
            raise ConfigurationError("Invalid or duplicate assessment.")
        for value in factors.values():
            if value is not None:
                _int(value, minimum=0, maximum=100)
        graph._text(entry["reason"], 240)
        result[pk] = entry
    return result


def _score(document, policy):
    factors = document["factors"]
    missing = [key for key in FACTORS if factors[key] is None and policy["weights"][key]]
    contributions = {
        key: None if factors[key] is None else policy["weights"][key] *
        (100-factors[key] if key in COSTS else factors[key])
        for key in FACTORS
    }
    return {"score_bp": None if missing else sum(value or 0 for value in contributions.values()),
            "missing_weighted_factors": missing, "contributions_bp": contributions,
            "x": factors[policy["x_axis"]], "y": factors[policy["y_axis"]]}


def source_membership(rows, provider):
    """Canonical provider identity set, independently reproducible from source fixture."""
    identities = []
    for row in rows:
        observation = row["observation"]
        if observation.get("provider") != provider or not observation.get("external_id"):
            return None
        identities.append({"kind": row["kind"], "external_id": observation["external_id"]})
    identities.sort(key=lambda item: (item["kind"], item["external_id"]))
    if len({(item["kind"], item["external_id"]) for item in identities}) != len(identities):
        raise GovernanceConflict("Duplicate sealed provider work identity.")
    return graph._seal("portfolio-source-work-v1", identities)


def _partition(node, rows, graph_row):
    observation = node["observation"]
    counts = {}
    for kind in ("issue", "pull"):
        selected = [row for row in rows if row["kind"] == kind]
        counts[kind] = {"observed": len(selected),
                        "open": sum(row["observation"]["state"] == "open" and not row["observation"]["conflict"] for row in selected),
                        "unknown": sum(row["observation"]["state"] == "unknown" or row["observation"]["conflict"] for row in selected),
                        "expected": None}
    return {"repository_id": node["native_id"], "provider": observation["provider"],
            "external_id": observation["external_id"], "name": observation["name"],
            "enabled": observation["enabled"], "registry_status": observation["registry_status"],
            "dependency_coverage": graph._coverage_at(node, graph_row.created_at, graph_row.freshness_days),
            "work_counts": counts, "work_digest": graph._seal("portfolio-work-v1", rows),
            "source_membership_digest": source_membership(rows, observation["provider"]),
            "scope": "local_retained_work_only", "provider_complete": False}


def _summary(row):
    return {"snapshot_id": row.pk, "number": row.number, "digest": row.digest,
            "graph_id": row.graph_id, "policy_id": row.policy_id,
            "repository_count": row.repository_count, "investment_count": row.investment_count,
            "scope": "sealed_local_registry", "provider_census_verified": False,
            "analysis_consumption_verified": False}


def _workspace():
    policy = WorkspacePolicy.objects.filter(pk=1).first()
    reservations = graph._bounded(Reservation.objects.filter(released_at__isnull=True)
                                  .order_by("pk"), 100)
    latest = WorkspaceEvent.objects.order_by("-sequence").first()
    recent = list(WorkspaceEvent.objects.filter(operation="reservation.acquire").order_by("-sequence")[:20])
    recent.reverse()
    acquisitions = [{"event_id": event.pk, "sequence": event.sequence,
                     "demand_id": event.evidence["demand_id"], "digest": digest(event.evidence)} for event in recent]
    return {"observed_at": timezone.now().isoformat(), "limit": policy.limit if policy else 3,
            "policy_version": policy.version if policy else None,
            "active": len(reservations), "available": max(0, (policy.limit if policy else 3)-len(reservations)),
            "active_demand_ids": sorted(r.demand_id for r in reservations),
            "active_reservation_ids": [r.pk for r in reservations],
            "latest_event_id": latest.pk if latest else None,
            "latest_event_digest": digest(latest.evidence) if latest else None,
            "recent_acquisitions": acquisitions,
            "observed_context_changes": sum(a["demand_id"] != b["demand_id"] for a, b in zip(acquisitions, acquisitions[1:])),
            "scope": "local_procedural_slots_not_provider_capacity"}


def _seal(graph_row, policy, partitions, assessments, workspace=None):
    if workspace:
        return graph._seal("portfolio-snapshot-v2",
                           [{"graph_digest": graph_row.digest, "policy_digest": policy.digest,
                             "workspace": workspace}] + partitions + assessments)
    return graph._seal("portfolio-snapshot-v1",
                       [{"graph_digest": graph_row.digest, "policy_digest": policy.digest}]
                       + partitions + assessments)


def _load(snapshot_id):
    _int(snapshot_id)
    row = PortfolioSnapshot.objects.select_related("graph", "policy").filter(pk=snapshot_id).first()
    if row is None:
        raise ConfigurationError("Unknown portfolio snapshot.")
    graph_row, _, _ = graph._load(row.graph_id)
    _policy_view(row.policy)
    partitions, assessments = [], []
    for partition in graph._bounded(row.partitions.order_by("repository_id"), graph.MAX_NODES):
        if (partition.document["repository_id"] != partition.repository_id
                or digest(partition.document) != partition.digest):
            raise GovernanceConflict("Portfolio partition integrity mismatch.")
        partitions.append(partition.document)
    for assessment in graph._bounded(row.assessments.order_by("revision_id"), graph.MAX_NODES):
        if (assessment.document["revision_id"] != assessment.revision_id
                or digest(assessment.document) != assessment.digest):
            raise GovernanceConflict("Portfolio assessment integrity mismatch.")
        assessments.append(assessment.document)
    if (len(partitions) != row.repository_count or len(assessments) != row.investment_count
            or _seal(graph_row, row.policy, partitions, assessments, row.workspace_evidence) != row.digest):
        raise GovernanceConflict("Portfolio snapshot seal mismatch.")
    return row, partitions, assessments


def capture(*, actor, expected_number, graph_id, policy_id, command_id, assessments):
    """Seal every graph repository and current investment; never infer missing assessments."""
    _int(expected_number, minimum=0, maximum=2**31-2)
    _int(graph_id)
    _int(policy_id)
    _command(command_id)
    supplied = _assessments(assessments)
    fingerprint = graph._seal("portfolio-request-v1",
        [{"expected_number": expected_number, "graph_id": graph_id, "policy_id": policy_id}]
        + [supplied[pk] for pk in sorted(supplied)])
    with local_operation(actor=actor, operation="portfolio.capture", resource="portfolio") as auth:
        prior = PortfolioSnapshot.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.request_digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Portfolio capture command conflicts.")
            _load(prior.pk)
            return _summary(prior)
        latest = PortfolioSnapshot.objects.order_by("-number").first()
        if expected_number != (latest.number if latest else 0):
            raise GovernanceConflict("Portfolio snapshot changed.")
        if latest and graph_id < latest.graph_id:
            raise ConfigurationError("Historical graph cannot replace current trajectory.")
        policy = PortfolioPolicy.objects.filter(pk=policy_id).first()
        if policy is None:
            raise ConfigurationError("Unknown scoring policy.")
        _policy_view(policy)
        graph_row, nodes, _ = graph._load(graph_id)
        if graph_row.seal_version != 2:
            raise ConfigurationError("Sealed native work membership required.")
        work = defaultdict(list)
        for entry in graph._work_load(graph_row):
            work[entry["repository_id"]].append(entry)
        partitions = sorted((_partition(node, work[node["native_id"]], graph_row)
                             for node in nodes if node["kind"] == "repository"),
                            key=lambda entry: entry["repository_id"])
        investments = {node["native_id"]: node["observation"] for node in nodes
                       if node["kind"] == "strategy" and node["observation"]["current"]
                       and node["observation"]["strategic_kind"] == "investment"}
        if set(supplied) - investments.keys():
            raise ConfigurationError("Assessment outside current graph investments.")
        documents = []
        for pk, observation in sorted(investments.items()):
            entry = supplied.get(pk, {"revision_id": pk, "factors": dict.fromkeys(FACTORS),
                                     "mandatory": False, "reason": "Not assessed"})
            documents.append({**entry, "item_id": observation["item_id"], "key": observation["name"],
                              "lifecycle": observation["lifecycle"], "assessed": pk in supplied})
        workspace = _workspace()
        row = PortfolioSnapshot.objects.create(number=expected_number+1, graph=graph_row, policy=policy,
            workspace_evidence=workspace,
            digest=_seal(graph_row, policy, partitions, documents, workspace), command_id=command_id,
            request_digest=fingerprint, repository_count=len(partitions), investment_count=len(documents),
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        for entry in partitions:
            PortfolioPartition.objects.create(snapshot=row, repository_id=entry["repository_id"],
                                              document=entry, digest=digest(entry))
        for entry in documents:
            PortfolioAssessment.objects.create(snapshot=row, revision_id=entry["revision_id"],
                                               document=entry, digest=digest(entry))
        return _summary(row)


def inspect(*, actor, snapshot_id, section, offset=0, limit=30):
    """Deterministic complete pages, including empty and unassessed partitions."""
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="portfolio.inspect", resource="portfolio"):
        row, partitions, assessments = _load(snapshot_id)
        if section == "repositories":
            values = partitions
        elif section == "investments":
            values = [{**entry, **_score(entry, row.policy.document)} for entry in assessments]
        else:
            raise ConfigurationError("Unknown portfolio section.")
        return {**_summary(row), "section": section, **graph._page(values, offset, limit)}


def rank(*, actor, snapshot_id, alternate_policy_id=None, offset=0, limit=30):
    """Explain assessed investments; unscored and archived items remain visible."""
    _int(limit, maximum=30)
    if alternate_policy_id is not None:
        _int(alternate_policy_id)
    with local_operation(actor=actor, operation="portfolio.rank", resource="portfolio"):
        row, _, assessments = _load(snapshot_id)
        policy = row.policy if alternate_policy_id is None else PortfolioPolicy.objects.filter(pk=alternate_policy_id).first()
        if policy is None:
            raise ConfigurationError("Unknown alternate policy.")
        _policy_view(policy)
        values = [{**entry, **_score(entry, policy.document)} for entry in assessments]
        values.sort(key=lambda entry: (entry["lifecycle"] == "archived", not entry["mandatory"],
            entry["score_bp"] is None, -(entry["score_bp"] or 0), entry["item_id"]))
        return {**_summary(row), "evaluated_policy_id": policy.pk, "policy_digest": policy.digest,
                "what_if": policy.pk != row.policy_id, "interpretation": "advisory_investment_order_not_work_admission",
                **graph._page(values, offset, limit)}


def trajectory(*, actor, item_id, offset=0, limit=20):
    """Historical investment points with explicit discontinuities when policy changes."""
    _int(item_id)
    _int(limit, maximum=20)
    _int(offset, minimum=0)
    with local_operation(actor=actor, operation="portfolio.trajectory", resource="portfolio"):
        rows = graph._bounded(PortfolioAssessment.objects.filter(revision__item_id=item_id)
                              .select_related("snapshot__policy").order_by("snapshot__number"), graph.MAX_NODES)
        points = []
        previous = rows[offset-1].snapshot.policy_id if 0 < offset <= len(rows) else None
        for assessment in rows[offset:offset+limit]:
            row, _, entries = _load(assessment.snapshot_id)
            entry = next(value for value in entries if value["revision_id"] == assessment.revision_id)
            points.append({"snapshot_id": row.pk, "number": row.number, "revision_id": entry["revision_id"],
                           "policy_id": row.policy_id, "policy_changed": previous is not None and previous != row.policy_id,
                           "observed_at": row.created_at.isoformat(), "x_axis": row.policy.document["x_axis"],
                           "y_axis": row.policy.document["y_axis"], **_score(entry, row.policy.document)})
            previous = row.policy_id
        return {"item_id": item_id, "items": points, "total": len(rows),
                "next_cursor": offset+limit if offset+limit < len(rows) else None}


def list_snapshots(*, actor, after_id=0, limit=30):
    _int(after_id, minimum=0)
    _int(limit, maximum=30)
    with local_operation(actor=actor, operation="portfolio.list", resource="portfolio"):
        rows = list(PortfolioSnapshot.objects.filter(pk__gt=after_id).order_by("pk")[:limit+1])
        return {"snapshots": [_summary(row) for row in rows[:limit]],
                "next_cursor": rows[limit-1].pk if len(rows) > limit else None}
