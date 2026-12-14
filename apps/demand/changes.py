"""Owner-governed packages and exact revision evidence; never merge or dispatch."""

from django.db.models import F
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Record
from apps.events.services import publish
from apps.governance.services import local_operation

from .change_fixtures import FixturePull, blockers, validate
from .contracts import positive
from .fixture_provider import PROVIDER
from .models import (
    DemandItem, Package, PackageDecision, PackageLine, PackagePull,
    PullObservation, PullRequest, Repository,
)
from .services import DemandConflict, FRESHNESS_WINDOW

MAX_LINES = 32
MAX_LINKS = 16
MAX_PACKAGE_LINKS = 100


def observe_pull(*, actor, source):
    """Persist observation and immutable delivery identity atomically."""
    if type(source) is not FixturePull:
        raise ConfigurationError("Only read-only fixture evidence is supported.")
    delivery, payload, stamp = source.read()
    fingerprint = digest(payload)
    with local_operation(actor=actor, operation="change.pull.observe", resource=f"github:{payload['repository_id']}"):
        repo = Repository.objects.filter(provider=PROVIDER, external_id=payload["repository_id"], enabled=True).first()
        if repo is None:
            raise DemandConflict("Repository outside enabled scope.")
        if stamp > timezone.now():
            raise ConfigurationError("Future evidence unavailable.")
        prior = PullObservation.objects.filter(delivery_id=delivery).first()
        if prior is not None:
            if prior.digest != fingerprint or prior.pull.repository_id != repo.pk:
                raise DemandConflict("Delivery identity reused.")
            return prior
        pull = PullRequest.objects.filter(external_id=payload["id"]).select_related("latest").first()
        if pull is not None and (pull.repository_id != repo.pk or pull.number != payload["number"]):
            raise DemandConflict("Pull identity changed.")
        if pull is None:
            if PullRequest.objects.filter(repository=repo, number=payload["number"]).exists():
                raise DemandConflict("Repository PR number collision.")
            pull = PullRequest.objects.create(repository=repo, external_id=payload["id"], number=payload["number"])
        latest = pull.latest
        result = "current"
        if latest is not None and stamp < latest.source_time:
            result = "older"
        elif latest is not None and stamp == latest.source_time:
            result = "duplicate" if fingerprint == latest.digest else "conflict"
            if result == "conflict":
                pull.conflict = True
                pull.save(update_fields=("conflict",))
        observation = PullObservation.objects.create(
            pull=pull, delivery_id=delivery, payload=payload, digest=fingerprint,
            source_time=stamp, result=result,
        )
        if result == "current":
            pull.latest = observation
            pull.conflict = False
            pull.save(update_fields=("latest", "conflict"))
        publish(event_type="change.pull.observed", producer="demand",
                payload={"pull_id": pull.pk, "observation_id": observation.pk})
        return observation


def _record(pk):
    positive(pk)
    row = Record.objects.filter(pk=pk, native_node__isnull=True).first()
    if row is None:
        raise DemandConflict("Typed record unavailable.")
    if (DemandItem.objects.filter(record=row).exists() or Package.objects.filter(record=row).exists()
            or PackageLine.objects.filter(record=row).exists()):
        raise DemandConflict("Record already classified.")
    return row


def create_package(*, actor, demand_id, record_id):
    positive(demand_id)
    with local_operation(actor=actor, operation="change.package.create", resource=f"demand:{demand_id}"):
        item = DemandItem.objects.filter(pk=demand_id, kind="request").first()
        if item is None:
            raise DemandConflict("Request unavailable.")
        package = Package.objects.create(demand=item, record=_record(record_id))
        publish(event_type="change.package.created", producer="demand", payload={"package_id": package.pk})
        return package


def _package(pk):
    positive(pk)
    package = Package.objects.select_related("record", "demand__record").filter(pk=pk).first()
    if package is None:
        raise DemandConflict("Package unavailable.")
    return package


def _claim(pk, version):
    positive(pk)
    positive(version)
    if Package.objects.filter(pk=pk, version=version).update(version=F("version") + 1) != 1:
        raise DemandConflict("Package changed; refresh.")
    return _package(pk)


def add_line(*, actor, package_id, expected_version, record_id):
    with local_operation(actor=actor, operation="change.line.add", resource=f"package:{package_id}"):
        package = _claim(package_id, expected_version)
        if package.lines.count() >= MAX_LINES:
            raise DemandConflict("Package line budget exceeded.")
        line = PackageLine.objects.create(package=package, record=_record(record_id))
        publish(event_type="change.package.changed", producer="demand",
                payload={"package_id": package.pk, "sequence": package.version})
        return line


def link_pull(*, actor, package_id, expected_version, line_id, pull_id):
    positive(line_id)
    positive(pull_id)
    with local_operation(actor=actor, operation="change.pull.link", resource=f"package:{package_id}"):
        package = _claim(package_id, expected_version)
        line = package.lines.filter(pk=line_id).first()
        pull = PullRequest.objects.filter(pk=pull_id, repository__enabled=True).first()
        if (line is None or pull is None or line.pull_links.count() >= MAX_LINKS
                or PackagePull.objects.filter(line__package=package).count() >= MAX_PACKAGE_LINKS):
            raise DemandConflict("Line or scoped pull unavailable.")
        if pull.repository.provider != PROVIDER:
            raise DemandConflict("Live pull linking requires an authenticated work adapter.")
        if line.pull_links.filter(pull=pull).exists():
            raise DemandConflict("Pull already linked.")
        link = PackagePull.objects.create(line=line, pull=pull)
        publish(event_type="change.package.changed", producer="demand",
                payload={"package_id": package.pk, "sequence": package.version})
        return link


def _evidence(package):
    lines = list(package.lines.select_related("record").order_by("pk")[:MAX_LINES + 1])
    if len(lines) > MAX_LINES or PackagePull.objects.filter(line__package=package).count() > MAX_PACKAGE_LINKS:
        raise DemandConflict("Package exceeds evidence budget.")
    reasons = [] if lines else ["no-lines"]
    merged = bool(lines)
    evidence = {"package_id": package.pk, "record_version": package.record.version,
                "demand_id": package.demand_id, "demand_version": package.demand.record.version, "lines": []}
    now = timezone.now()
    for line in lines:
        links = list(line.pull_links.select_related("pull__latest", "pull__repository").order_by("pk")[:MAX_LINKS + 1])
        if len(links) > MAX_LINKS:
            raise DemandConflict("Line exceeds evidence budget.")
        entry = {"id": line.pk, "record_version": line.record.version, "pulls": []}
        if not links:
            reasons.append(f"line:{line.pk}:no-pulls")
            merged = False
        for link in links:
            pull = link.pull
            latest = pull.latest
            prefix = f"pull:{pull.pk}:"
            if pull.repository.provider != PROVIDER:
                reasons.append(prefix + "live-authoritative-evidence-unavailable")
                merged = False
                continue
            if latest is None:
                reasons.append(prefix + "unavailable")
                merged = False
                continue
            p = latest.payload
            if (latest.pull_id != pull.pk or latest.result != "current"
                    or validate(p) != latest.source_time or digest(p) != latest.digest
                    or p["id"] != pull.external_id or p["repository_id"] != pull.repository.external_id
                    or p["number"] != pull.number):
                raise DemandConflict("Stored pull evidence identity or digest conflicts.")
            entry["pulls"].append({"id": pull.pk, "repository": pull.repository_id,
                                  "observation": latest.pk, "digest": latest.digest,
                                  "head": p["head"], "base": p["base"], "state": p["state"],
                                  "merge_commit": p["merge_commit"]})
            if not pull.repository.enabled or pull.conflict:
                reasons.append(prefix + "scope-or-conflict")
            if latest.source_time > now or latest.source_time < now - FRESHNESS_WINDOW:
                reasons.append(prefix + "stale")
            reasons.extend(prefix + reason for reason in blockers(p))
            merged = merged and p["state"] == "merged"
        evidence["lines"].append(entry)
    return evidence, sorted(set(reasons)), merged


def preview(*, actor, package_id):
    with local_operation(actor=actor, operation="change.package.preview", resource=f"package:{package_id}") as auth:
        package = _package(package_id)
        evidence, reasons, merged = _evidence(package)
        fingerprint = digest(evidence)
        approval = digest({"package": package.pk, "version": package.version,
                           "evidence": fingerprint, "actor": auth.actor_id, "epoch": auth.owner_epoch})
        latest = package.decisions.order_by("-sequence").first()
        return {"package_id": package.pk, "version": package.version, "evidence": evidence,
                "blockers": reasons, "merged": merged, "approval_digest": approval,
                "decision": latest.kind if latest else None,
                "decision_current": bool(latest and latest.sequence == package.version
                                         and latest.evidence_digest == fingerprint
                                         and latest.owner_epoch == auth.owner_epoch
                                         and latest.actor_id == auth.actor_id and not reasons)}


def _decision(package, auth, kind, evidence, fingerprint):
    event = publish(event_type="change.package.decision", producer="demand",
                    payload={"package_id": package.pk, "sequence": package.version})
    return PackageDecision.objects.create(
        package=package, sequence=package.version, kind=kind, actor_id=auth.actor_id,
        owner_epoch=auth.owner_epoch, evidence=evidence, evidence_digest=fingerprint, event=event,
    )


def review(*, actor, package_id, expected_version, approval_digest):
    """Explicit local review; never approves a native GitHub review."""
    with local_operation(actor=actor, operation="change.package.review", resource=f"package:{package_id}") as auth:
        package = _claim(package_id, expected_version)
        evidence, reasons, _ = _evidence(package)
        fingerprint = digest(evidence)
        expected = digest({"package": package.pk, "version": expected_version,
                           "evidence": fingerprint, "actor": auth.actor_id, "epoch": auth.owner_epoch})
        if reasons or expected != approval_digest:
            raise DemandConflict("Exact current eligible evidence required.")
        return _decision(package, auth, "reviewed", evidence, fingerprint)


def accept(*, actor, package_id, expected_version):
    """Explicit acceptance of observed merged evidence; no external effect."""
    with local_operation(actor=actor, operation="change.package.accept", resource=f"package:{package_id}") as auth:
        package = _claim(package_id, expected_version)
        evidence, reasons, merged = _evidence(package)
        fingerprint = digest(evidence)
        reviewed = package.decisions.order_by("-sequence").first()
        if (reasons or not merged or reviewed is None or reviewed.kind != "reviewed"
                or reviewed.sequence != expected_version or reviewed.owner_epoch != auth.owner_epoch
                or reviewed.actor_id != auth.actor_id or reviewed.evidence_digest != fingerprint):
            raise DemandConflict("Current reviewed and merged evidence required.")
        return _decision(package, auth, "accepted", evidence, fingerprint)
