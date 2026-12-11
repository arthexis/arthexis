"""Fixture-only census reconciliation; never assert live provider coverage."""

from uuid import UUID
from datetime import datetime, timedelta

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph, portfolio
from .models import PortfolioCensusPage
from .products import _int

ZERO = "0" * 64
STATUSES = ("included", "excluded", "inaccessible", "failed", "archived", "stale", "unknown")
MAX_PAGES = 300
PAGE_SIZE = 30


def _uuid(value):
    try:
        result = UUID(value)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigurationError("Canonical census UUID required.") from exc
    if str(result) != value:
        raise ConfigurationError("Canonical census UUID required.")
    return result


def _identity(row):
    return row["provider"], row["external_id"]


def _entries(entries):
    if type(entries) is not list or len(entries) > PAGE_SIZE:
        raise ConfigurationError("Bounded census page required.")
    seen = set()
    for row in entries:
        fields = {"provider", "external_id", "name", "status", "reason", "expected_issues", "expected_pulls"}
        if type(row) is not dict or row.keys() not in (fields, fields | {"source_membership_digest", "source_observed_at"}):
            raise ConfigurationError("Invalid fixture census entry.")
        graph._text(row["provider"], 40)
        _int(row["external_id"])
        graph._text(row["name"], 240)
        graph._text(row["reason"], 240)
        if row["status"] not in STATUSES or _identity(row) in seen:
            raise ConfigurationError("Duplicate or invalid fixture census identity.")
        for key in ("expected_issues", "expected_pulls"):
            if row[key] is not None:
                _int(row[key], minimum=0)
        if "source_membership_digest" in row:
            value = row["source_membership_digest"]
            if value is not None and (type(value) is not str or len(value) != 64 or any(c not in "0123456789abcdef" for c in value)):
                raise ConfigurationError("Invalid source work membership digest.")
            graph._stamp(row["source_observed_at"])
        seen.add(_identity(row))
    return entries


def _document(row):
    return {"census_id": str(row.census_id), "snapshot_id": row.snapshot_id,
            "number": row.number, "expected_total": row.expected_total, "final": row.final,
            "previous_digest": row.previous_digest, "entries": row.entries}


def _pages(census_id):
    pages = graph._bounded(PortfolioCensusPage.objects.filter(census_id=census_id).order_by("number"), MAX_PAGES)
    seen, previous = set(), ZERO
    for number, page in enumerate(pages, 1):
        if (page.number != number or page.previous_digest != previous
                or digest(_document(page)) != page.digest
                or page.snapshot_id != pages[0].snapshot_id
                or page.expected_total != pages[0].expected_total
                or (number > 1 and pages[number-2].final)):
            raise GovernanceConflict("Census page chain integrity mismatch.")
        for entry in _entries(page.entries):
            key = _identity(entry)
            if key in seen:
                raise GovernanceConflict("Repeated census identity.")
            seen.add(key)
        previous = page.digest
    return pages, seen


def append(*, actor, census_id, snapshot_id, number, expected_total, final, previous_digest, entries, command_id):
    census = _uuid(census_id)
    portfolio._command(command_id)
    _int(snapshot_id)
    _int(number, maximum=MAX_PAGES)
    _int(expected_total, minimum=0, maximum=graph.MAX_NODES)
    if type(final) is not bool or type(previous_digest) is not str or len(previous_digest) != 64:
        raise ConfigurationError("Explicit page boundary required.")
    entries = _entries(entries)
    if not entries and not final:
        raise ConfigurationError("Nonterminal empty census page.")
    document = {"census_id": census_id, "snapshot_id": snapshot_id, "number": number,
                "expected_total": expected_total, "final": final, "previous_digest": previous_digest,
                "entries": entries}
    fingerprint = digest(document)
    with local_operation(actor=actor, operation="portfolio.census.append", resource="portfolio") as auth:
        existing = PortfolioCensusPage.objects.filter(command_id=command_id).first()
        if existing:
            if (existing.digest != fingerprint or digest(_document(existing)) != fingerprint
                    or existing.actor_id != auth.actor_id or existing.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Census command conflicts.")
            return {"census_id": census_id, "number": number, "digest": fingerprint, "final": final}
        portfolio._load(snapshot_id)
        pages, seen = _pages(census)
        if (number != len(pages)+1 or previous_digest != (pages[-1].digest if pages else ZERO)
                or (pages and (pages[-1].final or pages[0].snapshot_id != snapshot_id
                    or pages[0].expected_total != expected_total or pages[0].owner_epoch != auth.owner_epoch
                    or pages[0].actor_id != auth.actor_id))):
            raise GovernanceConflict("Census page boundary changed.")
        keys = {_identity(entry) for entry in entries}
        if seen & keys or len(seen | keys) > expected_total:
            raise ConfigurationError("Census identity count or uniqueness mismatch.")
        PortfolioCensusPage.objects.create(census_id=census, snapshot_id=snapshot_id, number=number,
            expected_total=expected_total, final=final, previous_digest=previous_digest,
            entries=entries, digest=fingerprint, command_id=command_id,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return {"census_id": census_id, "number": number, "digest": fingerprint, "final": final}


def _reconcile(census_id):
    pages, seen = _pages(_uuid(census_id))
    if not pages:
        raise ConfigurationError("Unknown fixture census.")
    row, partitions, _ = portfolio._load(pages[0].snapshot_id)
    local = {_identity(p): p for p in partitions}
    supplied = {_identity(e): e for page in pages for e in page.entries}
    reconciled = []
    for key in sorted(local.keys() | supplied.keys()):
        partition, entry = local.get(key), supplied.get(key)
        status = "missing_from_fixture" if entry is None else entry["status"]
        if entry and status == "included":
            if partition is None:
                status = "unregistered"
            elif not partition["enabled"]:
                status = "disabled"
            elif (entry["expected_issues"] is None or entry["expected_pulls"] is None
                    or any(partition["work_counts"][k]["unknown"] for k in ("issue", "pull"))):
                status = "unknown_counts_or_state"
            elif (entry["expected_issues"] != partition["work_counts"]["issue"]["observed"]
                    or entry["expected_pulls"] != partition["work_counts"]["pull"]["observed"]):
                status = "count_mismatch"
            else:
                status = "fixture_counts_match"
        identity_status = "not_applicable"
        if status == "fixture_counts_match":
            source = entry.get("source_membership_digest")
            observed = partition.get("source_membership_digest")
            stamp = entry.get("source_observed_at")
            stale = (stamp is not None and datetime.fromisoformat(stamp[:-1] + "+00:00")
                     < row.graph.created_at - timedelta(days=row.graph.freshness_days))
            identity_status = ("unknown" if source is None or observed is None
                               else "stale" if stale else "match" if source == observed else "mismatch")
        reconciled.append({"provider": key[0], "external_id": key[1],
            "repository_id": partition["repository_id"] if partition else None,
            "name": entry["name"] if entry else partition["name"], "status": status,
            "reason": entry["reason"] if entry else "Local repository absent from supplied enumeration",
            "expected_issues": entry["expected_issues"] if entry else None,
            "expected_pulls": entry["expected_pulls"] if entry else None,
            "observed_issues": partition["work_counts"]["issue"]["observed"] if partition else None,
            "observed_pulls": partition["work_counts"]["pull"]["observed"] if partition else None,
            "dependency_coverage": partition["dependency_coverage"] if partition else "unknown",
            "work_digest": partition["work_digest"] if partition else None,
            "source_membership_status": identity_status,
            "source_membership_digest": entry.get("source_membership_digest") if entry else None,
            "local_membership_digest": partition.get("source_membership_digest") if partition else None,
            "source_observed_at": entry.get("source_observed_at") if entry else None})
    complete = pages[-1].final and len(seen) == pages[0].expected_total
    summary = {"census_id": census_id, "snapshot_id": row.pk,
               "expected_total": pages[0].expected_total, "enumerated_total": len(seen),
               "union_total": len(reconciled), "final": pages[-1].final,
               "fixture_enumeration_complete": complete,
               "fixture_work_counts_reconciled": complete and all(
                   e["status"] in ("fixture_counts_match", "excluded", "archived") for e in reconciled),
               "fixture_work_identities_reconciled": complete and all(
                   e["status"] in ("excluded", "archived") or
                   (e["status"] == "fixture_counts_match" and e["source_membership_status"] == "match") for e in reconciled),
               "provider_census_verified": False, "chain_digest": pages[-1].digest,
               "manifest_digest": graph._seal("portfolio-census-v2",
                   [{"snapshot_digest": row.digest, "chain_digest": pages[-1].digest}] + reconciled)}
    return row, summary, reconciled


def inspect(*, actor, census_id, offset=0, limit=30):
    _int(limit, maximum=PAGE_SIZE)
    with local_operation(actor=actor, operation="portfolio.census.inspect", resource="portfolio"):
        _, summary, entries = _reconcile(census_id)
        page = graph._page(entries, offset, limit)
        return {**summary, **page, "page_digest": digest({"manifest": summary["manifest_digest"],
                                                        "offset": offset, "items": page["items"]})}


def partition_detail(*, actor, census_id, repository_id, offset=0, limit=30):
    _int(repository_id)
    _int(limit, maximum=PAGE_SIZE)
    with local_operation(actor=actor, operation="portfolio.partition.detail", resource="portfolio"):
        row, summary, entries = _reconcile(census_id)
        partition = next((e for e in entries if e["repository_id"] == repository_id), None)
        if partition is None:
            raise ConfigurationError("Unknown local census partition.")
        work = [entry for entry in graph._work_load(row.graph) if entry["repository_id"] == repository_id]
        if graph._seal("portfolio-work-v1", work) != partition["work_digest"]:
            raise GovernanceConflict("Partition detail integrity mismatch.")
        page = graph._page(work, offset, limit)
        return {"manifest_digest": summary["manifest_digest"], "repository_id": repository_id,
                "work_digest": partition["work_digest"], **page,
                "page_digest": digest({"manifest": summary["manifest_digest"], "repository_id": repository_id,
                                       "offset": offset, "items": page["items"]})}


def verify_pages(*, actor, census_id, manifest_digest, page_digests):
    """Verify a complete fixed-size manifest page transcript, not cognition or detail reads."""
    if type(page_digests) is not list or len(page_digests) > 200:
        raise ConfigurationError("Bounded manifest transcript required.")
    with local_operation(actor=actor, operation="portfolio.census.verify", resource="portfolio"):
        _, summary, rows = _reconcile(census_id)
        expected = [digest({"manifest": summary["manifest_digest"], "offset": offset,
                            "items": rows[offset:offset+PAGE_SIZE]})
                    for offset in range(0, max(1, len(rows)), PAGE_SIZE)]
        verified = manifest_digest == summary["manifest_digest"] and expected == page_digests
        return {"census_id": census_id, "manifest_digest": summary["manifest_digest"],
                "expected_pages": len(expected), "submitted_pages": len(page_digests),
                "manifest_transcript_verified": verified, "analysis_consumption_verified": False}


def verify_detail(*, actor, census_id, repository_id, manifest_digest, page_digests):
    """Verify exact fixed-size detail page transcript for a single repository."""
    _int(repository_id)
    if type(page_digests) is not list or len(page_digests) > 334:
        raise ConfigurationError("Bounded detail transcript required.")
    with local_operation(actor=actor, operation="portfolio.partition.verify", resource="portfolio"):
        row, summary, entries = _reconcile(census_id)
        partition = next((entry for entry in entries if entry["repository_id"] == repository_id), None)
        if partition is None:
            raise ConfigurationError("Unknown local census partition.")
        work = [entry for entry in graph._work_load(row.graph) if entry["repository_id"] == repository_id]
        if graph._seal("portfolio-work-v1", work) != partition["work_digest"]:
            raise GovernanceConflict("Partition detail integrity mismatch.")
        expected = [digest({"manifest": summary["manifest_digest"], "repository_id": repository_id,
                            "offset": offset, "items": work[offset:offset+PAGE_SIZE]})
                    for offset in range(0, max(1, len(work)), PAGE_SIZE)]
        return {"repository_id": repository_id, "manifest_digest": summary["manifest_digest"],
                "expected_pages": len(expected), "submitted_pages": len(page_digests),
                "detail_transcript_verified": manifest_digest == summary["manifest_digest"] and expected == page_digests,
                "analysis_consumption_verified": False}


def _detail_digests(manifest, repository_id, work):
    return [digest({"manifest": manifest, "repository_id": repository_id,
                    "offset": offset, "items": work[offset:offset+PAGE_SIZE]})
            for offset in range(0, max(1, len(work)), PAGE_SIZE)]


def verify_complete(*, actor, census_id, manifest_digest, manifest_transcript_digest, detail_transcript_digest):
    """Compare client-computed transcripts for the entire sealed local scope.

    This verifies deterministic transcript coverage, not cognition, identity-level
    remote enumeration or live provider completeness. Clients can stream hashes.
    """
    with local_operation(actor=actor, operation="portfolio.census.verify_complete", resource="portfolio"):
        row, summary, entries = _reconcile(census_id)
        manifest = summary["manifest_digest"]
        expected_manifest = [digest({"manifest": manifest, "offset": offset,
                            "items": entries[offset:offset+PAGE_SIZE]})
                            for offset in range(0, max(1, len(entries)), PAGE_SIZE)]
        grouped = {}
        for work in graph._work_load(row.graph):
            grouped.setdefault(work["repository_id"], []).append(work)
        details = []
        for entry in entries:
            repository_id = entry["repository_id"]
            if repository_id is None:
                continue
            work = grouped.get(repository_id, [])
            if graph._seal("portfolio-work-v1", work) != entry["work_digest"]:
                raise GovernanceConflict("Partition detail integrity mismatch.")
            pages = _detail_digests(manifest, repository_id, work)
            details.append({"repository_id": repository_id, "page_count": len(pages),
                            "transcript_digest": graph._seal("portfolio-detail-transcript-v1", pages)})
        manifest_ok = (manifest_digest == manifest and
                       manifest_transcript_digest == graph._seal("portfolio-manifest-transcript-v1", expected_manifest))
        details_ok = (manifest_digest == manifest and
                      detail_transcript_digest == graph._seal("portfolio-all-detail-transcripts-v1", details))
        return {"census_id": census_id, "manifest_digest": manifest,
                "manifest_pages": len(expected_manifest), "local_partitions": len(details),
                "detail_pages": sum(entry["page_count"] for entry in details),
                "manifest_transcript_verified": manifest_ok, "detail_transcript_verified": details_ok,
                "complete_local_transcript_verified": manifest_ok and details_ok,
                "fixture_enumeration_complete": summary["fixture_enumeration_complete"],
                "fixture_work_counts_reconciled": summary["fixture_work_counts_reconciled"],
                "fixture_work_identities_reconciled": summary["fixture_work_identities_reconciled"],
                "analysis_consumption_verified": False, "provider_census_verified": False}


def empty_partitions(*, actor, census_id, offset=0, limit=30):
    """Read explicit empty detail pages in bounded batches; nonlocal rows are excluded."""
    _int(limit, maximum=PAGE_SIZE)
    with local_operation(actor=actor, operation="portfolio.partition.empty", resource="portfolio"):
        row, summary, entries = _reconcile(census_id)
        nonempty = {work["repository_id"] for work in graph._work_load(row.graph)}
        manifest = summary["manifest_digest"]
        values = []
        for entry in entries:
            pk = entry["repository_id"]
            if pk is None or pk in nonempty:
                continue
            if graph._seal("portfolio-work-v1", []) != entry["work_digest"]:
                raise GovernanceConflict("Empty partition integrity mismatch.")
            values.append({"repository_id": pk, "work_digest": entry["work_digest"],
                           "page_digest": _detail_digests(manifest, pk, [])[0]})
        return {"census_id": census_id, "manifest_digest": manifest, **graph._page(values, offset, limit)}
