"""Fail-closed repository retirement planning; historical receipts are retained."""
from datetime import timedelta

from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from .github_work import current
from .models import (Issue, ProductRevision, ReleaseInstallation, Repository,
                     RepositoryDeployment, Reservation, StrategicLink)
from .repository_activity import _date

MAX_AGE = timedelta(minutes=5)


def assigned_systems(repository):
    """Scope comes from repository-linked deployment records, not the fleet registry."""
    receipts = RepositoryDeployment.objects.filter(repository=repository)
    installations = ReleaseInstallation.objects.filter(artifact__component__repository=repository)
    return sorted(set(receipts.values_list("target", flat=True)) |
                  set(installations.values_list("target", flat=True)))


def _plan(repository, inventory):
    if repository.provider != "github-inventory-v1" or repository.enabled or repository.status == "retired":
        raise ConfigurationError("Retirement requires an inventory repository.")
    if type(inventory) is not dict or inventory.keys() != {"captured_at", "nodes"}:
        raise ConfigurationError("Invalid deployment inventory.")
    stamp = _date(inventory["captured_at"])
    now = timezone.now()
    if stamp > now or now - stamp > MAX_AGE:
        raise ConfigurationError("Deployment inventory is not fresh.")
    tracked = set(assigned_systems(repository))
    rows = inventory["nodes"]
    if type(rows) is not list or len(rows) > 200:
        raise ConfigurationError("Invalid node inventory.")
    seen, blockers = set(), []
    for row in rows:
        if (type(row) is not dict or row.keys() != {"node", "complete", "repository_ids"}
                or type(row["node"]) is not str or not row["node"] or len(row["node"]) > 80
                or row["node"] in seen or type(row["complete"]) is not bool
                or type(row["repository_ids"]) is not list or len(row["repository_ids"]) > 200
                or any(type(i) is not int or i < 1 for i in row["repository_ids"])):
            raise ConfigurationError("Invalid node deployment evidence.")
        seen.add(row["node"])
        if row["node"] in tracked and not row["complete"]:
            blockers.append("unknown deployment inventory: " + row["node"])
        if repository.external_id in row["repository_ids"]:
            blockers.append("deployed: " + row["node"])
    for node in sorted(tracked - seen):
        blockers.append("missing tracked system: " + node)
    if Issue.objects.filter(repository=repository, state="open").exists():
        blockers.append("open tracked issues")
    try:
        work_cache = current(repository)
    except ConfigurationError:
        work_cache = None
        blockers.append("GitHub work cache changed; refresh required")
    if work_cache is not None and work_cache.open_pulls:
        blockers.append("open GitHub pull requests")
    if Reservation.objects.filter(released_at__isnull=True,
            demand__issue_links__issue__repository=repository).exists():
        blockers.append("active reservations")
    if StrategicLink.objects.filter(Q(repository=repository) |
            Q(component__repository=repository) | Q(issue__repository=repository) |
            Q(pull__repository=repository)).exists():
        blockers.append("strategic references require review")
    latest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
    revisions = ProductRevision.objects.filter(
        pk=Subquery(latest.values("pk")[:1]), components__repository=repository).distinct()
    doc = {"repository": repository.name, "external_id": repository.external_id,
           "version": repository.version, "status": repository.status,
           "products": list(revisions.order_by("pk").values("pk", "product_id", "number", "digest")),
           "tracked_nodes": sorted(tracked), "observed_nodes": sorted(seen & tracked),
           "inventory_digest": digest(inventory),
           "blockers": sorted(blockers)}
    if work_cache is not None:
        doc["work_digest"] = work_cache.membership_digest
    return {**doc, "digest": digest(doc), "eligible": not blockers,
            "provider_authority": False}


def preview(*, actor, repository_id, inventory):
    """Inspect an owner-supplied snapshot; never grant provider deletion authority."""
    with local_operation(actor=actor, operation="repository.retirement.preview",
                         resource=f"repository:{repository_id}"):
        repository = Repository.objects.filter(pk=repository_id).first()
        if repository is None:
            raise ConfigurationError("Unknown repository.")
        return _plan(repository, inventory)
