"""Fresh owner-local activation evidence, never dispatch or authorization."""
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from . import github_work
from .change_fixtures import _sha
from .models import Repository, RepositoryRuntime
from .repository_activity import _date

SOURCES = {
    ("arthexis/gway-agent-ops", "gway-001"): ("agentops_active_entrypoint", "not_applicable"),
    ("arthexis/gway-remote", "gway-001"): ("mcp_pinned_process", "healthy"),
    ("arthexis/gway-remote", "watchtower"): ("watchtower_pinned_processes", "healthy"),
    ("arthexis/arthexis", "ocpp-abb-1"): ("arthexis_pinned_process", "healthy"),
}
FIELDS = {"repository", "target", "revision", "observed_at", "probe", "runtime_state"}


def ingest(*, actor, rows):
    if type(rows) is not list or len(rows) > len(SOURCES):
        raise ConfigurationError("Invalid runtime observation batch.")
    with local_operation(actor=actor, operation="repository.runtime.import", resource="catalog") as auth:
        seen, created = set(), 0
        for row in rows:
            if type(row) is not dict or set(row) != FIELDS:
                raise ConfigurationError("Invalid runtime observation.")
            if any(type(row[k]) is not str for k in ("repository", "target", "probe", "runtime_state")):
                raise ConfigurationError("Invalid runtime source.")
            key = row["repository"], row["target"]
            source = SOURCES.get(key)
            if source is None or key in seen or row["probe"] != source[0]:
                raise ConfigurationError("Unexpected runtime source.")
            seen.add(key)
            stamp = _date(row["observed_at"])
            if not timezone.now() - github_work.MAX_AGE <= stamp <= timezone.now():
                raise ConfigurationError("Runtime observation is stale or future-dated.")
            if row["runtime_state"] == "unknown":
                if row["revision"] is not None:
                    raise ConfigurationError("Unknown runtime cannot assert revision.")
            else:
                _sha(row["revision"])
                if row["runtime_state"] != source[1]:
                    raise ConfigurationError("Invalid runtime proof.")
            repo = Repository.objects.filter(provider=github_work.PROVIDER, name=key[0]).exclude(status="retired").first()
            if repo is None:
                raise ConfigurationError("Runtime repository unavailable.")
            fingerprint = digest({"owner_epoch": auth.owner_epoch, "observation": row})
            if RepositoryRuntime.objects.filter(digest=fingerprint).exists():
                continue
            RepositoryRuntime.objects.create(repository=repo, target=key[1], observed_at=stamp,
                document=row, digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
            created += 1
        return {"created": created}


def current(*, repository, target, revision, epoch):
    """Newest observation only: rollback, conflict, failure or expiry revokes proof."""
    source = SOURCES.get((repository.name, target))
    if not source:
        return None
    rows = RepositoryRuntime.objects.filter(repository=repository, target=target, owner_epoch=epoch)
    row = rows.order_by("-observed_at", "-pk").first()
    if row is None:
        return None
    data = row.document
    if (digest({"owner_epoch": epoch, "observation": data}) != row.digest
            or data["repository"] != repository.name or data["target"] != target
            or data["probe"] != source[0] or _date(data["observed_at"]) != row.observed_at):
        raise ConfigurationError("Runtime observation integrity mismatch.")
    if (rows.filter(observed_at=row.observed_at).exclude(digest=row.digest).exists()
            or not timezone.now() - github_work.MAX_AGE <= row.observed_at <= timezone.now()
            or data["revision"] != revision or data["runtime_state"] != source[1]):
        return None
    return {"target": target, "observation_id": row.pk, "digest": row.digest,
            "observed_at": data["observed_at"], "revision": revision, "runtime_state": source[1]}


def component_activation(component, revision, epoch):
    """All explicitly declared destinations must match the native merged SHA."""
    from .release_trains import _repository
    targets = component.get("activation_targets", [])
    if not targets or not revision:
        return []
    repo = _repository(component)
    return [proof for target in targets
            if (proof := current(repository=repo, target=target, revision=revision, epoch=epoch))]
