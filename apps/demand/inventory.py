"""Owner-attested snapshot import, not an authenticated GitHub adapter."""
import re
from datetime import date

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import local_operation

from .contracts import issue_payload, positive, repository_name
from .models import InventoryImport, Issue, Observation, Repository

PROVIDER = "github-inventory-v1"
MAX_REPOSITORIES = 200
MAX_ITEMS = 100
OWNER = re.compile(r"[A-Za-z0-9_.-]{1,100}")
BRANCH = re.compile(r"[A-Za-z0-9_./-]{1,200}")


def _shape(value, keys):
    if type(value) is not dict or value.keys() != set(keys.split()):
        raise ConfigurationError("Invalid inventory shape.")


def validate(document):
    canonical_json(document)
    _shape(document, "schema_version source owner captured_on repositories issues pull_requests")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise ConfigurationError("Unsupported inventory version.")
    if document["source"] != "owner-attested-github-inventory":
        raise ConfigurationError("Unknown inventory source.")
    owner = document["owner"]
    if type(owner) is not str or not OWNER.fullmatch(owner):
        raise ConfigurationError("Invalid account scope.")
    try:
        day = date.fromisoformat(document["captured_on"])
        if day.isoformat() != document["captured_on"]:
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ConfigurationError("Invalid capture date.") from exc
    repos = document["repositories"]
    if type(repos) is not list or not 1 <= len(repos) <= MAX_REPOSITORIES:
        raise ConfigurationError("Invalid repository inventory size.")
    ids, names = set(), set()
    for row in repos:
        _shape(row, "id name visibility archived default_branch")
        positive(row["id"])
        repository_name(row["name"])
        if (row["id"] in ids or row["name"].lower() in names
                or row["name"].split("/")[0].lower() != owner.lower()
                or row["visibility"] not in ("public", "private", "internal")
                or type(row["archived"]) is not bool
                or type(row["default_branch"]) is not str
                or not BRANCH.fullmatch(row["default_branch"])):
            raise ConfigurationError("Conflicting or invalid repository metadata.")
        ids.add(row["id"])
        names.add(row["name"].lower())
    object_ids, locators = set(), set()
    for category in ("issues", "pull_requests"):
        rows = document[category]
        if type(rows) is not list or len(rows) > MAX_ITEMS:
            raise ConfigurationError("Invalid work inventory size.")
        for row in rows:
            stamp = issue_payload(row)
            locator = (row["repository_id"], row["number"])
            if (row["repository_id"] not in ids or row["id"] in object_ids
                    or locator in locators or stamp.date() > day):
                raise ConfigurationError("Conflicting or out-of-scope work metadata.")
            object_ids.add(row["id"])
            locators.add(locator)
    return document


def _project(document, *, write):
    counts = {"repositories": 0, "issues": 0, "pull_references": len(document["pull_requests"]),
              "existing_repositories": 0, "existing_issues": 0}
    repositories = {}
    for row in sorted(document["repositories"], key=lambda r: r["id"]):
        status = "archived" if row["archived"] else "inventory-only"
        repo = Repository.objects.filter(provider=PROVIDER, external_id=row["id"]).first()
        if repo is not None:
            if (repo.enabled or repo.name != row["name"] or repo.status != status
                    or repo.observed_at is not None or repo.poll_generation != 0):
                raise ConfigurationError("Repository requires explicit reconciliation.")
            counts["existing_repositories"] += 1
        else:
            counts["repositories"] += 1
            if write:
                repo = Repository.objects.create(provider=PROVIDER, external_id=row["id"],
                    name=row["name"], enabled=False, status=status)
        repositories[row["id"]] = repo
    for row in document["issues"]:
        repo = repositories[row["repository_id"]]
        fingerprint = digest(row)
        stamp = issue_payload(row)
        issue = Issue.objects.filter(provider=PROVIDER, external_id=row["id"]).first()
        if repo and Issue.objects.filter(repository=repo, number=row["number"]).exclude(
                provider=PROVIDER, external_id=row["id"]).exists():
            raise ConfigurationError("Repository issue number conflicts.")
        if issue is not None:
            if (repo is None or issue.repository_id != repo.pk or issue.number != row["number"]
                    or issue.payload_digest != fingerprint or issue.conflict or issue.poll_generation):
                raise ConfigurationError("Issue requires explicit reconciliation.")
            counts["existing_issues"] += 1
        else:
            counts["issues"] += 1
            if write:
                from django.utils import timezone

                issue = Issue.objects.create(provider=PROVIDER, external_id=row["id"],
                    repository=repo, number=row["number"], title=row["title"], state=row["state"],
                    remote_updated_at=stamp, observed_at=timezone.now(), payload_digest=fingerprint)
                Observation.objects.create(issue=issue, repository=repo, source="inventory",
                    result="created", payload=row, payload_digest=fingerprint)
    return counts


def preview(*, actor, document):
    document = validate(document)
    fingerprint = digest(document)
    with local_operation(actor=actor, operation="inventory.preview", resource="inventory"):
        prior = InventoryImport.objects.filter(digest=fingerprint).first()
        counts = _project(document, write=False)
        return {"digest": fingerprint, "counts": counts, "receipt_id": prior.pk if prior else None,
                "provider_authority": False}


def commit(*, actor, document, expected_digest):
    document = validate(document)
    fingerprint = digest(document)
    if fingerprint != expected_digest:
        raise ConfigurationError("Inventory digest changed.")
    with local_operation(actor=actor, operation="inventory.import", resource="inventory") as auth:
        prior = InventoryImport.objects.filter(digest=fingerprint).first()
        if prior:
            _project(document, write=False)
            if digest(prior.document) != fingerprint:
                raise ConfigurationError("Inventory receipt integrity mismatch.")
            return {"receipt_id": prior.pk, "digest": fingerprint, "counts": prior.counts,
                    "replayed": True, "provider_authority": False}
        counts = _project(document, write=True)
        row = InventoryImport.objects.create(digest=fingerprint, document=document, counts=counts,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
        return {"receipt_id": row.pk, "digest": fingerprint, "counts": counts,
                "replayed": False, "provider_authority": False}
