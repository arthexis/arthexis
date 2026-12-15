"""Local strategic traceability, never an implementation or publication authority."""

from uuid import UUID

from django.db.models import OuterRef, Subquery
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, authorize, local_operation
from apps.workflows import models as workflows

from . import changes, models, github_work, work_admission
from .change_fixtures import blockers, validate
from .products import _int, _key
from .services import FRESHNESS_WINDOW
from .strategy import _text

TARGETS = {
    "repository": models.Repository, "component": models.ProductComponent,
    "demand": models.DemandItem, "issue": models.Issue, "pull": models.PullRequest,
    "package": models.Package, "package_decision": models.PackageDecision,
    "release": models.ProductRelease, "artifact": models.ReleaseArtifact,
    "pull_observation": models.PullObservation, "prerequisite": models.StrategicRevision,
    "slice": models.PackageLine, "workflow": workflows.WorkflowInstance,
    "workflow_revision": workflows.WorkflowRevision, "transition": workflows.Transition,
    "simulation": workflows.SimulationReceipt,
}
MAX_LINKS = 100
MAX_GRAPH = 200


def _uuid(value):
    if type(value) is not UUID:
        raise ConfigurationError("Exact command UUID required.")


def _revision(key, number=None):
    rows = models.StrategicRevision.objects.select_related("item").filter(item__key=key)
    if number is not None:
        rows = rows.filter(number=number)
    row = rows.order_by("-number").first()
    if row is None:
        raise ConfigurationError("Unknown strategic revision.")
    return row


def _latest_links(row):
    return row.link_sets.order_by("-number").first()


def _current(row):
    return row.item.revisions.order_by("-number").values_list("pk", flat=True).first() == row.pk


def _link_document(links):
    if type(links) is not list or len(links) > MAX_LINKS:
        raise ConfigurationError("Bounded strategic link list required.")
    result = set()
    for link in links:
        if type(link) is not dict or link.keys() != {"kind", "target_id"}:
            raise ConfigurationError("Invalid strategic link shape.")
        kind = link["kind"]
        if type(kind) is not str or kind not in TARGETS:
            raise ConfigurationError("Unknown strategic link kind.")
        identity = (kind, _int(link["target_id"]))
        if identity in result:
            raise ConfigurationError("Duplicate strategic link.")
        result.add(identity)
    return [{"kind": kind, "target_id": pk} for kind, pk in sorted(result)]


def _link_integrity(row):
    links = list(row.links.order_by("kind", "target_id").values("kind", "target_id"))
    expected = digest({"key": row.revision.item.key, "revision": row.revision.number,
                       "expected_link_revision": row.number - 1, "links": _link_document(links), "reason": row.reason})
    if expected != row.digest:
        raise GovernanceConflict("Strategic link set integrity mismatch.")
    return links


def _describe_links(row):
    return {"link_set_id": row.pk, "strategic_revision_id": row.revision_id,
            "number": row.number, "reason": row.reason, "digest": row.digest,
            "actor_id": row.actor_id, "owner_epoch": row.owner_epoch,
            "links": _link_integrity(row)}


def _check_cycles(row, targets):
    """Bounded identity traversal of current prerequisite edges, fail closed."""
    pending = list(targets)
    visited = set()
    while pending:
        item_id = pending.pop()
        if item_id == row.item_id:
            raise ConfigurationError("Strategic prerequisite cycle.")
        if item_id in visited:
            continue
        visited.add(item_id)
        if len(visited) > MAX_GRAPH:
            raise ConfigurationError("Prerequisite graph exceeds validation budget.")
        current = models.StrategicRevision.objects.filter(item_id=item_id).order_by("-number").first()
        link_set = _latest_links(current) if current else None
        if link_set:
            pending.extend(link_set.links.filter(kind="prerequisite")
                           .values_list("prerequisite__item_id", flat=True))


def replace(*, actor, key, revision, expected_link_revision, links, reason, command_id):
    """Review a complete replacement, retaining prior links and native target identities."""
    _key(key)
    _int(revision)
    _int(expected_link_revision, minimum=0, maximum=2**31 - 2)
    _uuid(command_id)
    reason = _text(reason, 240)
    document = _link_document(links)
    fingerprint = digest({"key": key, "revision": revision, "expected_link_revision": expected_link_revision,
                          "links": document, "reason": reason})
    with local_operation(actor=actor, operation="strategy.links.replace", resource=f"strategy:{key}") as auth:
        prior = models.StrategicLinkSet.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Strategic link command conflicts.")
            return _describe_links(prior)
        row = _revision(key, revision)
        if not _current(row):
            raise GovernanceConflict("Strategic revision changed.")
        current = _latest_links(row)
        if expected_link_revision != (current.number if current else 0):
            raise GovernanceConflict("Strategic links changed.")
        affected = work_admission.linked_repositories(document)
        if models.RepositoryRetirement.objects.filter(repository_id__in=affected).exists() or models.Repository.objects.filter(
                pk__in=affected, status="retired").exists():
            raise GovernanceConflict("Retiring work cannot acquire new strategic references.")
        github_work.evidence(work_admission.strategy_scope(key, revision, document, expected_link_revision),
                             key=f"dispatch:{command_id}")
        prerequisites = []
        for entry in document:
            kind, pk = entry["kind"], entry["target_id"]
            target = TARGETS[kind].objects.filter(pk=pk).first()
            if target is None:
                raise ConfigurationError("Unknown typed strategic target.")
            if kind == "prerequisite":
                if not _current(target) or target.lifecycle == "archived":
                    raise ConfigurationError("Prerequisite must reference a current active revision.")
                prerequisites.append(target.item_id)
        _check_cycles(row, prerequisites)
        link_set = models.StrategicLinkSet.objects.create(
            revision=row, number=expected_link_revision + 1, reason=reason, command_id=command_id,
            digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        )
        for entry in document:
            models.StrategicLink.objects.create(link_set=link_set, **entry,
                                                **{entry["kind"] + "_id": entry["target_id"]})
        return _describe_links(link_set)


def inspect(*, actor, key, revision, link_revision=None):
    """Read historical or latest exact relationships; absent is not an empty reviewed set."""
    _key(key)
    _int(revision)
    if link_revision is not None:
        _int(link_revision)
    with local_operation(actor=actor, operation="strategy.links.inspect", resource=f"strategy:{key}"):
        row = _revision(key, revision)
        sets = row.link_sets.all()
        if link_revision is not None:
            sets = sets.filter(number=link_revision)
        link_set = sets.order_by("-number").first()
        if link_revision is not None and link_set is None:
            raise ConfigurationError("Unknown link revision.")
        return {"strategic_revision_id": row.pk, "link_set": _describe_links(link_set) if link_set else None}


def _pull_state(observation):
    if observation is None:
        return "unknown"
    pull = observation.pull
    payload = observation.payload
    if (digest(payload) != observation.digest or validate(payload) != observation.source_time
            or payload["id"] != pull.external_id or payload["number"] != pull.number
            or payload["repository_id"] != pull.repository.external_id):
        raise GovernanceConflict("Pull evidence integrity mismatch.")
    if pull.repository.provider == github_work.PROVIDER:
        # Compact live metadata is not an authenticated check/merge observation.
        return "unavailable"
    if (observation.result != "current" or pull.latest_id != observation.pk or pull.conflict
            or not pull.repository.enabled):
        return "superseded_or_unavailable"
    now = timezone.now()
    if not now - FRESHNESS_WINDOW <= observation.source_time <= now:
        return "stale"
    if blockers(payload):
        return "blocked"
    return "merged" if payload["state"] == "merged" else "open"


def _issue_state(issue):
    now = timezone.now()
    if not issue.repository.enabled or issue.conflict:
        return "unavailable"
    if not now - FRESHNESS_WINDOW <= issue.observed_at <= now:
        return "stale"
    return issue.state


def _work_status(link):
    if link.kind == "issue":
        return _issue_state(link.issue)
    if link.kind == "pull":
        return _pull_state(link.pull.latest)
    if link.kind == "pull_observation":
        return _pull_state(link.pull_observation)
    if link.kind == "package_decision":
        decision = link.package_decision
        if digest(decision.evidence) != decision.evidence_digest:
            raise GovernanceConflict("Package evidence integrity mismatch.")
        return "historical_" + decision.kind
    if link.kind == "package":
        evidence, reasons, merged = changes._evidence(link.package)
        latest = link.package.decisions.order_by("-sequence").first()
        if latest and digest(latest.evidence) != latest.evidence_digest:
            raise GovernanceConflict("Package decision integrity mismatch.")
        if reasons:
            return "blocked_or_stale"
        return "accepted" if merged and latest and latest.kind == "accepted" and latest.evidence_digest == digest(evidence) else (
            "merged" if merged else "pending")
    if link.kind == "workflow":
        return link.workflow.status
    if link.kind == "transition":
        return "historical_" + link.transition.status
    if link.kind == "simulation":
        return "simulation_" + link.simulation.result["status"]
    if link.kind == "slice":
        return "linked_slice_not_accepted"
    if link.kind in ("release", "artifact"):
        return "declared_not_publication"
    return "linked_not_evaluated"


def _decision_view(decision):
    if digest(decision.evidence) != decision.evidence_digest:
        raise GovernanceConflict("Strategic acceptance integrity mismatch.")
    return {"acceptance_id": decision.pk, "link_set_id": decision.link_set_id,
            "evidence_digest": decision.evidence_digest, "evidence": decision.evidence,
            "actor_id": decision.actor_id, "owner_epoch": decision.owner_epoch,
            "created_at": decision.created_at.isoformat()}


def _verification(link_set, value):
    kind, pk = value["kind"], value["evidence_id"]
    check = value["check"]
    if not link_set.links.filter(kind=kind, target_id=pk).exists():
        raise ConfigurationError("Unlinked criterion evidence.")
    if kind == "pull_observation":
        observation = models.PullObservation.objects.get(pk=pk)
        if (not link_set.links.filter(kind="pull", target_id=observation.pull_id).exists()
                or _pull_state(observation) != "merged"):
            raise ConfigurationError("Current merged PR and exact linked observation required.")
        if not any(entry["name"] == check and entry["conclusion"] == "success"
                   for entry in observation.payload["checks"]):
            raise ConfigurationError("Passing named check required.")
        return observation.digest, "source_check"
    if kind == "simulation":
        receipt = workflows.SimulationReceipt.objects.select_related("revision", "subject").get(pk=pk)
        if (digest(receipt.result) != receipt.result_digest
                or digest(receipt.revision.graph) != receipt.revision.digest
                or receipt.result["graph_digest"] != receipt.revision.digest
                or receipt.result["effects"] is not False):
            raise GovernanceConflict("Simulation evidence integrity mismatch.")
        if (check != "simulation_success" or receipt.result["status"] != "success"
                or receipt.subject.version != receipt.subject_version
                or not link_set.links.filter(kind="workflow_revision", target_id=receipt.revision_id).exists()):
            raise ConfigurationError("Exact successful simulation with current subject required.")
        return receipt.result_digest, "simulation_only"
    if kind == "transition":
        receipt = workflows.Transition.objects.select_related("instance__subject", "revision").get(pk=pk)
        instance = receipt.instance
        if digest(receipt.revision.graph) != receipt.revision.digest:
            raise GovernanceConflict("Workflow revision integrity mismatch.")
        if (check != "workflow_success" or receipt.status != "success" or instance.status != "success"
                or instance.revision_id != receipt.revision_id or instance.subject.version != receipt.subject_version
                or instance.transitions.order_by("-sequence").values_list("pk", flat=True).first() != receipt.pk
                or not link_set.links.filter(kind="workflow", target_id=instance.pk).exists()):
            raise ConfigurationError("Exact current successful workflow transition required.")
        return digest({"id": receipt.pk, "request_digest": receipt.request_digest,
                       "revision_digest": receipt.revision.digest, "sequence": receipt.sequence,
                       "subject_version": receipt.subject_version, "status": receipt.status}), "workflow_receipt"
    raise ConfigurationError("Unsupported criterion evidence kind.")


def _criteria(row, link_set, verifications):
    """Owner maps each criterion to exact typed evidence, without inferring effects."""
    if row.item.kind not in ("feature", "story") or not row.criteria:
        raise ConfigurationError("Feature or story requires explicit acceptance criteria.")
    if type(verifications) is not list or len(verifications) != len(row.criteria):
        raise ConfigurationError("Every criterion requires explicit verification.")
    result = {}
    for value in verifications:
        if type(value) is not dict or value.keys() != {"criterion", "kind", "evidence_id", "check", "reason"}:
            raise ConfigurationError("Invalid criterion verification.")
        index = _int(value["criterion"], minimum=0, maximum=len(row.criteria)-1)
        _int(value["evidence_id"])
        if type(value["kind"]) is not str or value["kind"] not in ("pull_observation", "simulation", "transition"):
            raise ConfigurationError("Unsupported criterion evidence kind.")
        check = _text(value["check"], 100)
        reason = _text(value["reason"], 240)
        if index in result:
            raise ConfigurationError("Duplicate criterion evidence.")
        normalized = {**value, "check": check, "reason": reason}
        fingerprint, scope = _verification(link_set, normalized)
        result[index] = {**normalized, "evidence_digest": fingerprint, "scope": scope}
    return [result[index] for index in sorted(result)]


def _evidence(row, link_set, verifications, visited, budget):
    budget[0] -= 1
    if budget[0] < 0 or row.pk in visited:
        raise ConfigurationError("Prerequisite verification exceeds graph budget.")
    visited.add(row.pk)
    latest = _latest_links(row)
    if not _current(row) or row.lifecycle == "archived" or latest is None or latest.pk != link_set.pk:
        raise ConfigurationError("Current active strategic revision and link set required.")
    _link_integrity(link_set)
    verified = _criteria(row, link_set, verifications)
    prerequisites = []
    for target in link_set.links.filter(kind="prerequisite").select_related("prerequisite"):
        other = target.prerequisite
        current_set = _latest_links(other)
        decision = current_set.acceptances.order_by("-pk").first() if current_set else None
        if decision is None or not _acceptance_current(decision, visited, budget):
            raise ConfigurationError("Prerequisite has no current verified acceptance.")
        prerequisites.append(decision.pk)
    visited.remove(row.pk)
    return {"strategic_revision_id": row.pk, "strategic_digest": row.digest,
            "link_set_id": link_set.pk, "link_digest": link_set.digest,
            "criteria": verified, "prerequisite_acceptance_ids": sorted(prerequisites)}


def _acceptance_current(decision, visited=None, budget=None):
    if digest(decision.evidence) != decision.evidence_digest:
        raise GovernanceConflict("Strategic acceptance integrity mismatch.")
    raw = [{k: v for k, v in item.items() if k not in ("evidence_digest", "scope")} for item in decision.evidence["criteria"]]
    try:
        expected = _evidence(decision.link_set.revision, decision.link_set, raw, set(visited or ()), budget if budget is not None else [MAX_GRAPH])
    except ConfigurationError:
        return False
    try:
        scope = work_admission.linked_repositories(_link_integrity(decision.link_set))
        work = github_work.selected_evidence(scope)
    except ConfigurationError:
        return False
    if work:
        expected["github_work"] = work
    return digest(expected) == decision.evidence_digest


def _exact_set(key, revision, link_revision):
    row = _revision(key, revision)
    link_set = row.link_sets.filter(number=link_revision).first()
    if link_set is None:
        raise ConfigurationError("Unknown exact link set.")
    return row, link_set


def _review_digest(evidence, work):
    return digest({"evidence": evidence, "github_work": work}) if work else digest(evidence)


def acceptance_preview(*, actor, key, revision, link_revision, verifications, command_id=None):
    """Preview acceptance against the linked GitHub work refreshed for this request."""
    _key(key)
    _int(revision)
    _int(link_revision)
    resource = f"strategy:{key}"
    authorize(actor=actor, operation="strategy.acceptance.preview", resource=resource)
    scope = work_admission.acceptance_scope(key, revision, link_revision)
    live = models.Repository.objects.filter(pk__in=scope, provider=github_work.PROVIDER).exists()
    if live:
        _uuid(command_id)
    refresh_key = f"strategy-acceptance-preview:{command_id}" if command_id is not None else None
    if live:
        github_work.prepare(actor=actor, repository_ids=scope, key=refresh_key)
    with local_operation(actor=actor, operation="strategy.acceptance.preview", resource=resource):
        row, link_set = _exact_set(key, revision, link_revision)
        current = work_admission.acceptance_scope(key, revision, link_revision)
        if current != scope:
            raise GovernanceConflict("Preview work scope changed; refresh.")
        work = github_work.evidence(current, key=refresh_key)
        evidence = _evidence(row, link_set, verifications, set(), [MAX_GRAPH])
        return {"evidence": evidence, "evidence_digest": _review_digest(evidence, work)}


def accept(*, actor, key, revision, link_revision, verifications, expected_digest, command_id):
    _key(key)
    _int(revision)
    _int(link_revision)
    _uuid(command_id)
    fingerprint = digest({"key": key, "revision": revision, "link_revision": link_revision,
                          "verifications": verifications, "expected_digest": expected_digest})
    with local_operation(actor=actor, operation="strategy.acceptance.record", resource=f"strategy:{key}") as auth:
        prior = models.StrategicAcceptance.objects.filter(command_id=command_id).first()
        if prior:
            if (prior.request_digest != fingerprint or prior.actor_id != auth.actor_id
                    or prior.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Strategic acceptance command conflicts.")
            return _decision_view(prior)
        work = github_work.evidence(work_admission.acceptance_scope(key, revision, link_revision),
                                    key=f"dispatch:{command_id}")
        row, link_set = _exact_set(key, revision, link_revision)
        evidence = _evidence(row, link_set, verifications, set(), [MAX_GRAPH])
        if expected_digest != _review_digest(evidence, work):
            raise GovernanceConflict("Acceptance evidence changed; refresh.")
        selected = github_work.selected_evidence(work_admission.linked_repositories(_link_integrity(link_set)))
        if selected:
            evidence["github_work"] = selected
        return _decision_view(models.StrategicAcceptance.objects.create(
            link_set=link_set, command_id=command_id, evidence=evidence, evidence_digest=digest(evidence),
            request_digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch,
        ))


def delivery(*, actor, key, revision, link_revision=None):
    """Separate work status, owner acceptance and release declaration; no inferred publication."""
    _key(key)
    _int(revision)
    if link_revision is not None:
        _int(link_revision)
    with local_operation(actor=actor, operation="strategy.delivery.inspect", resource=f"strategy:{key}"):
        row = _revision(key, revision)
        link_set = _latest_links(row) if link_revision is None else _exact_set(key, revision, link_revision)[1]
        if link_set:
            _link_integrity(link_set)
        links = list(link_set.links.order_by("kind", "target_id")) if link_set else []
        work = [{"kind": link.kind, "target_id": link.target_id, "status": _work_status(link)} for link in links]
        decision = link_set.acceptances.order_by("-pk").first() if link_set else None
        states = [entry["status"] for entry in work if entry["kind"] == "pull"]
        implementation = ("unknown" if not states else "merged" if all(state == "merged" for state in states)
                          else "partial" if "merged" in states else "not_verified")
        return {"strategic_revision_id": row.pk, "link_set_id": link_set.pk if link_set else None,
                "links_reviewed": link_set is not None, "work": work, "implementation": implementation,
                "acceptance": _decision_view(decision) if decision else None,
                "acceptance_current": bool(decision and _acceptance_current(decision)),
                "release_status": "declared_only" if any(link.kind == "release" for link in links) else "unknown",
                "publication_verified": False}


def references(*, actor, kind, target_id, include_history, after_id=0, limit=50):
    """Reverse trace of a single native identity, including explicit unlinked work."""
    if type(kind) is not str or kind not in TARGETS:
        raise ConfigurationError("Unknown strategic link kind.")
    _int(target_id)
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    if type(include_history) is not bool:
        raise ConfigurationError("Explicit history selection required.")
    with local_operation(actor=actor, operation="strategy.references", resource=f"strategy:{kind}:{target_id}"):
        if not TARGETS[kind].objects.filter(pk=target_id).exists():
            raise ConfigurationError("Unknown native target.")
        all_links = models.StrategicLink.objects.filter(kind=kind, target_id=target_id)
        latest_revision = models.StrategicRevision.objects.filter(
            item_id=OuterRef("link_set__revision__item_id")).order_by("-number").values("pk")[:1]
        latest_set = models.StrategicLinkSet.objects.filter(
            revision_id=OuterRef("link_set__revision_id")).order_by("-number").values("pk")[:1]
        current = all_links.filter(link_set__revision_id=Subquery(latest_revision),
                                   link_set_id=Subquery(latest_set))
        count = current.count()
        rows = list((all_links if include_history else current).filter(pk__gt=after_id)
                    .select_related("link_set__revision__item").order_by("pk")[:limit + 1])
        result = []
        for link in rows[:limit]:
            link_set = link.link_set
            revision = link_set.revision
            result.append({"link_id": link.pk, "item_id": revision.item_id, "key": revision.item.key,
                           "revision": revision.number, "link_revision": link_set.number,
                           "current": _current(revision) and _latest_links(revision).pk == link_set.pk,
                           "archived": revision.lifecycle == "archived"})
        return {"kind": kind, "target_id": target_id, "native_identity_count": 1,
                "current_reference_count": count, "unlinked_current": count == 0,
                "references": result, "next_cursor": rows[limit - 1].pk if len(rows) > limit else None}


def acceptance_history(*, actor, key, revision, link_revision, after_id=0, limit=20):
    """Historical acceptance survives revised links, stale evidence and archival."""
    _key(key)
    _int(revision)
    _int(link_revision)
    _int(after_id, minimum=0)
    _int(limit, maximum=20)
    with local_operation(actor=actor, operation="strategy.acceptance.history", resource=f"strategy:{key}"):
        _, link_set = _exact_set(key, revision, link_revision)
        rows = list(link_set.acceptances.filter(pk__gt=after_id).order_by("pk")[:limit + 1])
        entries = []
        for row in rows[:limit]:
            if digest(row.evidence) != row.evidence_digest:
                raise GovernanceConflict("Historical acceptance integrity mismatch.")
            entries.append({"acceptance_id": row.pk, "evidence_digest": row.evidence_digest,
                            "actor_id": row.actor_id, "owner_epoch": row.owner_epoch,
                            "created_at": row.created_at.isoformat(), "current": _acceptance_current(row)})
        return {"link_set_id": link_set.pk, "acceptances": entries,
                "next_cursor": rows[limit - 1].pk if len(rows) > limit else None}


def aggregate(*, actor, kind, item_ids, after_id=0, limit=50):
    """Deduplicate native work for an explicit bounded set, never claim global coverage."""
    if type(kind) is not str or kind not in TARGETS:
        raise ConfigurationError("Unknown aggregate kind.")
    if type(item_ids) is not list or not 1 <= len(item_ids) <= 100:
        raise ConfigurationError("Explicit bounded strategic identities required.")
    ids = sorted(_int(pk) for pk in item_ids)
    if len(set(ids)) != len(ids):
        raise ConfigurationError("Duplicate strategic identity.")
    _int(after_id, minimum=0)
    _int(limit, maximum=100)
    with local_operation(actor=actor, operation="strategy.aggregate", resource="strategy"):
        if models.StrategicItem.objects.filter(pk__in=ids).count() != len(ids):
            raise ConfigurationError("Unknown strategic identity.")
        latest = models.StrategicRevision.objects.filter(item_id=OuterRef("pk")).order_by("-number").values("pk")[:1]
        items = models.StrategicItem.objects.filter(pk__in=ids).annotate(current_revision=Subquery(latest))
        revision_ids = list(items.values_list("current_revision", flat=True))
        if None in revision_ids:
            raise GovernanceConflict("Missing strategic revision.")
        revisions = models.StrategicRevision.objects.filter(pk__in=revision_ids)
        current_set = models.StrategicLinkSet.objects.filter(revision_id=OuterRef("pk")).order_by("-number").values("pk")[:1]
        selected = list(revisions.annotate(current_set=Subquery(current_set)).values("item_id", "lifecycle", "current_set"))
        active = [row for row in selected if row["lifecycle"] != "archived"]
        set_ids = [row["current_set"] for row in active if row["current_set"] is not None]
        links = models.StrategicLink.objects.filter(link_set_id__in=set_ids, kind=kind)
        unique = links.values_list("target_id", flat=True).distinct().order_by("target_id")
        page = list(unique.filter(target_id__gt=after_id)[:limit + 1])
        return {"kind": kind, "scope": "explicit_current_nonarchived_items",
                "item_ids": ids, "archived_item_ids": sorted(row["item_id"] for row in selected if row["lifecycle"] == "archived"),
                "unreviewed_item_ids": sorted(row["item_id"] for row in active if row["current_set"] is None),
                "reference_count": links.count(), "unique_count": unique.count(), "target_ids": page[:limit],
                "next_cursor": page[limit - 1] if len(page) > limit else None}


def acceptance_detail(*, actor, acceptance_id):
    """Retrieve exact historical verification evidence, not merely the latest decision."""
    _int(acceptance_id)
    with local_operation(actor=actor, operation="strategy.acceptance.detail", resource=f"strategy:acceptance:{acceptance_id}"):
        row = models.StrategicAcceptance.objects.filter(pk=acceptance_id).first()
        if row is None:
            raise ConfigurationError("Unknown strategic acceptance.")
        _link_integrity(row.link_set)
        return {"acceptance": _decision_view(row), "current": _acceptance_current(row)}
