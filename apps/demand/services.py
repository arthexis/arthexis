"""Owner-admitted local projection and demand operations; no remote writes."""

from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.configuration.models import Record
from apps.events.services import publish
from apps.governance.services import local_operation

from .contracts import issue_payload, positive, repository_name, verify_delivery
from .fixture_provider import MAX_PAGES, PROVIDER, FixtureSource
from .models import DemandItem, Issue, IssueLink, Observation, PollReceipt, Repository, WebhookDelivery


FRESHNESS_WINDOW = timedelta(minutes=15)


class DemandConflict(ConfigurationError):
    """Stale repository version, conflicting delivery, or unavailable scope."""


def register_repository(*, actor, external_id, name):
    positive(external_id)
    repository_name(name)
    with local_operation(actor=actor, operation="demand.repository.register", resource=f"github:{external_id}"):
        if Repository.objects.filter(provider=PROVIDER, external_id=external_id).exists():
            raise DemandConflict("Repository already registered.")
        return Repository.objects.create(provider=PROVIDER, external_id=external_id, name=name)


def _repository(external_id):
    positive(external_id)
    repository = Repository.objects.filter(
        provider=PROVIDER, external_id=external_id, enabled=True,
    ).first()
    if repository is None:
        raise DemandConflict("Repository not in enabled scope.")
    return repository


def disable_repository(*, actor, external_id, expected_version):
    positive(expected_version)
    with local_operation(actor=actor, operation="demand.repository.disable", resource=f"github:{external_id}"):
        repository = _repository(external_id)
        if Repository.objects.filter(pk=repository.pk, version=expected_version).update(
            enabled=False, status="disabled", version=F("version") + 1,
        ) != 1:
            raise DemandConflict("Repository changed.")
        repository.refresh_from_db()
        return repository


def _observe(repository, payload, source, generation=0):
    stamp = issue_payload(payload)
    if payload["repository_id"] != repository.external_id:
        raise DemandConflict("Issue is outside the observed repository scope.")
    fingerprint = digest(payload)
    issue = Issue.objects.filter(provider=PROVIDER, external_id=payload["id"]).first()
    now = timezone.now()
    # A repository-local issue number cannot identify two different issues.
    if Issue.objects.filter(repository=repository, number=payload["number"]).exclude(external_id=payload["id"], provider=PROVIDER).exists():
        raise DemandConflict("Repository issue number conflicts with another identity.")
    fields = dict(repository=repository, number=payload["number"], title=payload["title"],
                  state=payload["state"], remote_updated_at=stamp, payload_digest=fingerprint,
                  observed_at=now, conflict=False, poll_generation=generation)
    if issue is None:
        issue = Issue.objects.create(provider=PROVIDER, external_id=payload["id"], **fields)
        result = "created"
    elif stamp < issue.remote_updated_at:
        result = "older"
    elif stamp == issue.remote_updated_at:
        if fingerprint != issue.payload_digest:
            issue.conflict = True
            issue.save(update_fields=("conflict",))
            result = "conflict"
        else:
            # A duplicate cannot clear an outstanding same-revision conflict.
            if generation:
                issue.observed_at = now
                issue.poll_generation = generation
                issue.save(update_fields=("observed_at", "poll_generation"))
            result = "conflict" if issue.conflict else "duplicate"
    else:
        for key, value in fields.items():
            setattr(issue, key, value)
        issue.save(update_fields=tuple(fields))
        result = "updated"
    return Observation.objects.create(
        issue=issue, repository=repository, source=source, result=result,
        payload=payload, payload_digest=fingerprint,
    )


def ingest_webhook(*, actor, body, signature, fixture_key):
    """Verify and atomically persist a fixture inbox receipt and projection."""
    delivery_id, fingerprint, payload = verify_delivery(
        body=body, signature=signature, fixture_key=fixture_key,
    )
    with local_operation(actor=actor, operation="demand.webhook.ingest", resource=f"github:{payload['repository_id']}"):
        repository = _repository(payload["repository_id"])
        prior = WebhookDelivery.objects.filter(delivery_id=delivery_id).first()
        if prior is not None:
            if prior.repository_id != repository.pk or prior.digest != fingerprint:
                raise DemandConflict("Delivery ID reused for different content.")
            return prior
        observation = _observe(repository, payload, "webhook")
        receipt = WebhookDelivery.objects.create(
            repository=repository, delivery_id=delivery_id, digest=fingerprint,
            observation=observation,
        )
        publish(event_type="demand.issue.observed", producer="demand",
                payload={"repository_id": repository.pk, "observation_id": observation.pk})
        return receipt


def poll(*, actor, external_id, expected_version, source, max_pages=MAX_PAGES):
    """Reconcile a bounded fixture snapshot; never infer deletion from absence.

    Restart from page zero on each run. A continuation cursor is diagnostic,
    not a proof of a complete snapshot or permission to resume a live API.
    """
    positive(expected_version)
    if type(source) is not FixtureSource or type(max_pages) is not int or not 1 <= max_pages <= MAX_PAGES:
        raise ConfigurationError("Only bounded read-only fixtures are supported.")
    if positive(source.repository_id) != positive(external_id):
        raise DemandConflict("Fixture repository mismatch.")
    repository_name(source.name)
    with local_operation(actor=actor, operation="demand.repository.poll", resource=f"github:{external_id}"):
        repository = _repository(external_id)
        if repository.version != expected_version:
            raise DemandConflict("Repository changed.")
        generation = repository.poll_generation + 1
        status, cursor, pages, observed = "incomplete", 0, 0, 0
        conflict = False
        seen = set()
        while pages < max_pages:
            page = source.read(cursor)
            pages += 1
            if page.status != "ok":
                status = page.status
                break
            for payload in page.issues:
                issue_payload(payload)
                if payload["id"] in seen:
                    conflict = True
                seen.add(payload["id"])
                observation = _observe(repository, payload, "poll", generation)
                observed += 1
                conflict = conflict or observation.result in ("conflict", "older")
            cursor = page.next_cursor
            if cursor is None:
                status = "complete"
                break
        if conflict and status == "complete":
            status = "conflict"
        # A failed initial read cannot attest a repository rename.
        if pages and (observed or status == "complete"):
            repository.name = source.name
        repository.poll_generation = generation
        repository.status = status
        repository.observed_at = timezone.now()
        repository.version += 1
        repository.save(update_fields=("name", "poll_generation", "status", "observed_at", "version"))
        receipt = PollReceipt.objects.create(
            repository=repository, generation=generation, status=status,
            pages=pages, observed=observed, next_cursor=cursor,
        )
        publish(event_type="demand.repository.observed", producer="demand",
                payload={"repository_id": repository.pk, "poll_id": receipt.pk})
        return receipt


def create_demand(*, actor, record_id, kind):
    """Explicitly classify an existing local typed record; no remote side effect."""
    positive(record_id)
    if kind not in ("proposal", "request"):
        raise ConfigurationError("Invalid demand kind.")
    with local_operation(actor=actor, operation="demand.create", resource=f"record:{record_id}"):
        record = Record.objects.filter(pk=record_id).first()
        if record is None or record.native_node_id is not None:
            raise DemandConflict("Local demand record unavailable.")
        from .models import Package, PackageLine

        if (DemandItem.objects.filter(record=record).exists()
                or Package.objects.filter(record=record).exists()
                or PackageLine.objects.filter(record=record).exists()):
            raise DemandConflict("Record already classified as demand.")
        item = DemandItem.objects.create(record=record, kind=kind)
        publish(event_type="demand.created", producer="demand", payload={"demand_id": item.pk})
        return item


def link_issue(*, actor, demand_id, issue_id):
    """Many-to-many association; no local or external workflow transition."""
    positive(demand_id)
    positive(issue_id)
    with local_operation(actor=actor, operation="demand.link", resource=f"demand:{demand_id}"):
        demand = DemandItem.objects.filter(pk=demand_id).first()
        issue = Issue.objects.filter(pk=issue_id, repository__enabled=True).first()
        if demand is None or issue is None:
            raise DemandConflict("Demand or scoped issue unavailable.")
        prior = IssueLink.objects.filter(demand=demand, issue=issue).first()
        if prior is not None:
            return prior
        if issue.repository.provider != PROVIDER:
            # Inventory identities are not enabled live workflow adapters.
            raise DemandConflict("Live issue linking requires an authenticated work adapter.")
        link = IssueLink.objects.create(demand=demand, issue=issue)
        publish(event_type="demand.issue.linked", producer="demand",
                payload={"demand_id": demand.pk, "link_id": link.pk})
        return link


def inspect_repository(*, actor, external_id, after_id=0, limit=50):
    """Bounded local projection, with explicit freshness and conflict indicators."""
    if type(after_id) is not int or not 0 <= after_id <= 2**53 - 1 or type(limit) is not int or not 1 <= limit <= 100:
        raise ConfigurationError("Invalid projection page bounds.")
    positive(external_id)
    with local_operation(actor=actor, operation="demand.repository.inspect", resource=f"github:{external_id}"):
        repository = Repository.objects.filter(provider=PROVIDER, external_id=external_id).first()
        if repository is None:
            raise DemandConflict("Repository unavailable.")
        cutoff = timezone.now() - FRESHNESS_WINDOW
        rows = list(Issue.objects.filter(repository=repository, pk__gt=after_id).order_by("pk")[:limit + 1])
        return {
            "id": repository.external_id, "name": repository.name, "version": repository.version,
            "status": repository.status, "enabled": repository.enabled,
            "observed_at": repository.observed_at.isoformat() if repository.observed_at else None,
            "issues": [
                {"id": issue.pk, "external_id": issue.external_id, "number": issue.number,
                 "title": issue.title, "state": issue.state,
                 "updated_at": issue.remote_updated_at.isoformat(),
                 "observed_at": issue.observed_at.isoformat(),
                 "conflict": issue.conflict,
                 "stale": (not repository.enabled or repository.status != "complete"
                           or issue.conflict or issue.poll_generation != repository.poll_generation
                           or issue.observed_at < cutoff or repository.observed_at is None
                           or repository.observed_at < cutoff)}
                for issue in rows[:limit]
            ],
            "next_cursor": rows[limit - 1].pk if len(rows) > limit else None,
        }


def inspect_demand(*, actor, demand_id, after_id=0, limit=50):
    """Bounded local links; the record and workflow retain their own authority."""
    positive(demand_id)
    if type(after_id) is not int or not 0 <= after_id <= 2**53 - 1 or type(limit) is not int or not 1 <= limit <= 100:
        raise ConfigurationError("Invalid link page bounds.")
    with local_operation(actor=actor, operation="demand.inspect", resource=f"demand:{demand_id}"):
        demand = DemandItem.objects.filter(pk=demand_id).first()
        if demand is None:
            raise DemandConflict("Demand unavailable.")
        links = list(demand.issue_links.filter(pk__gt=after_id).select_related("issue").order_by("pk")[:limit + 1])
        return {
            "id": demand.pk, "kind": demand.kind, "record_id": demand.record_id,
            "links": [{"id": link.pk, "issue_id": link.issue_id,
                       "external_id": link.issue.external_id} for link in links[:limit]],
            "next_cursor": links[limit - 1].pk if len(links) > limit else None,
        }
