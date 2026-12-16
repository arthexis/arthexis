"""Read-only deployment evidence imported from terminal GWay receipts."""
import re
from datetime import timedelta

from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from .models import Repository, RepositoryDeployment
from .repository_activity import _date

APPLICATIONS = {
    "arthexis": "arthexis/arthexis",
    "agentops": "arthexis/gway-agent-ops",
    "lcd_sound": "arthexis/gway-lcd-sound",
    "odoo": "arthexis/odoo-gelectriic",
    "ocpp_reports": "arthexis/ocpp-reports",
}
FIELDS = {"application", "external_id", "target", "request_id", "revision",
          "state", "exit_code", "finished_at", "declaration_sha256"}


def ingest(*, actor, rows):
    if type(rows) is not list or not 1 <= len(rows) <= 200:
        raise ConfigurationError("Invalid deployment batch.")
    seen = set()
    created = 0
    with local_operation(actor=actor, operation="repository.deployment.import", resource="catalog") as auth:
        for row in rows:
            if type(row) is not dict or row.keys() != FIELDS:
                raise ConfigurationError("Invalid receipt fields.")
            for field, pattern in (
                ("target", r"[a-z][a-z0-9-]{1,63}"), ("request_id", r"[0-9a-f]{32}"),
                ("revision", r"[0-9a-f]{40}"), ("declaration_sha256", r"[0-9a-f]{64}"),
            ):
                if type(row[field]) is not str or re.fullmatch(pattern, row[field]) is None:
                    raise ConfigurationError("Invalid receipt identity.")
            app = row["application"]
            ext = row["external_id"]
            if type(app) is not str or app not in APPLICATIONS or type(ext) is not int or not 1 <= ext <= 2**53-1:
                raise ConfigurationError("Unknown receipt application.")
            repo = Repository.objects.filter(provider="github-inventory-v1", external_id=ext,
                                             name=APPLICATIONS[app], enabled=False).first()
            if repo is None:
                raise ConfigurationError("Receipt repository mismatch.")
            identity = (row["target"], row["request_id"])
            if identity in seen:
                raise ConfigurationError("Duplicate receipt in batch.")
            seen.add(identity)
            state, code = row["state"], row["exit_code"]
            valid_code = (type(code) is int and 0 <= code <= 255) or (state == "failed" and code is None)
            if state not in ("succeeded", "failed") or not valid_code:
                raise ConfigurationError("Terminal receipt required.")
            if (state == "succeeded") != (code == 0):
                raise ConfigurationError("Receipt state mismatch.")
            finished = _date(row["finished_at"])
            if finished > timezone.now() + timedelta(minutes=5):
                raise ConfigurationError("Future receipt time.")
            fingerprint = digest(row)
            prior = RepositoryDeployment.objects.filter(target=identity[0], request_id=identity[1]).first()
            if prior:
                if prior.digest != fingerprint:
                    raise ConfigurationError("Conflicting terminal receipt.")
                continue
            RepositoryDeployment.objects.create(repository=repo, target=identity[0], request_id=identity[1],
                finished_at=finished, succeeded=state == "succeeded", document=row,
                digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
            created += 1
    return {"receipts": len(seen), "created": created}


def target_receipts(*, actor, repository_ids):
    """Latest terminal attempt and success per repository/target, not current state."""
    from django.db.models import OuterRef, Subquery

    with local_operation(actor=actor, operation="repository.activity.list", resource="catalog"):
        query = RepositoryDeployment.objects.filter(repository_id__in=repository_ids)
        partition = query.filter(repository_id=OuterRef("repository_id"), target=OuterRef("target"))
        tail = partition.order_by("-finished_at", "-pk")
        successful = partition.filter(succeeded=True).order_by("-finished_at", "-pk")
        attempts = list(query.filter(pk=Subquery(tail.values("pk")[:1]))
                        .select_related("repository").order_by("repository__name", "target"))
        successes = {r.pk:r for r in query.filter(pk=Subquery(successful.values("pk")[:1]))}
        result = []
        by_target = {(r.repository_id,r.target):r for r in successes.values()}
        for row in attempts:
            success = by_target.get((row.repository_id,row.target))
            result.append({"repository_id":row.repository_id, "repository":row.repository.name,
                           "target":row.target, "attempt":row.document,
                           "success":success.document if success else None})
        return result
