"""Owner-only release evidence. Reads never enter a journaling operation."""
from django.http import Http404
from django.utils import timezone

from apps.configuration.codec import ConfigurationError, canonical_json, digest
from apps.governance.services import authorize
from . import github_work, release_trains, repository_runtime
from .change_fixtures import _stamp
from .models import RepositoryDeployment


def _failures(train, row, merged):
    if not merged:
        return []
    failures = RepositoryDeployment.objects.filter(
        repository__provider=github_work.PROVIDER, repository__external_id=row["repository_id"],
        repository__name=row["repository"], owner_epoch=train.owner_epoch, succeeded=False,
        target__in=row.get("activation_targets", []), document__revision=merged,
    ).order_by("-finished_at", "-pk")
    result = []
    for receipt in failures:
        doc = receipt.document
        if (digest(doc) != receipt.digest or doc["state"] != "failed"
                or doc["external_id"] != row["repository_id"] or doc["target"] != receipt.target
                or doc["request_id"] != receipt.request_id):
            raise ConfigurationError("Deployment receipt mismatch.")
        result.append(receipt)
    return result


def _component(train, row, recorded, current_epoch):
    merged = (recorded["projection"] or {}).get("merge_commit") if recorded["source"] == "merged" else None
    checks = recorded.get("check_evidence")
    stale = checks and not timezone.now() - github_work.MAX_AGE <= _stamp(checks["captured_at"]) <= timezone.now()
    live = release_trains._assessment(row, None) if current_epoch else {}
    exact = merged and live.get("source") == "merged" and live["projection"].get("merge_commit") == merged
    proofs = repository_runtime.component_activation(row, merged, train.owner_epoch) if exact else []
    active = {p["target"]: p for p in proofs}
    historical = {p["target"]: p for p in recorded.get("activation_evidence", [])}
    return {"row": row, "recorded": recorded, "merged": merged, "stale": stale,
            "targets": [{"name": t, "active": active.get(t), "previous": historical.get(t)}
                        for t in row.get("activation_targets", [])],
            "failures": _failures(train, row, merged)}


def snapshot(actor, key, inspection_id=None):
    """Show one immutable inspection with separate, current local activation proofs."""
    auth = authorize(actor=actor, operation="release.train.describe", resource=f"train:{key}")
    train = release_trains._train(key)
    history = train.inspections.order_by("-pk")
    selected = history.first()
    if inspection_id is not None:
        if not inspection_id.isascii() or not inspection_id.isdigit() or len(inspection_id) > 18:
            raise Http404
        selected = history.filter(pk=int(inspection_id)).first()
        if not selected:
            raise Http404
    data = {"train": train, "manifest": canonical_json(train.manifest), "inspection": selected}
    if selected:
        doc = selected.document
        if (digest(doc) != selected.digest or doc["manifest_digest"] != train.digest
                or selected.owner_epoch != train.owner_epoch):
            raise ConfigurationError("Inspection mismatch.")
        components = {c["key"]: c for c in doc["components"]}
        data.update(
            older=history.filter(pk__lt=selected.pk).values_list("pk", flat=True).first(),
            newer=history.filter(pk__gt=selected.pk).order_by("pk").values_list("pk", flat=True).first(),
            evidence=canonical_json(doc),
            components=[_component(train, row, components[row["key"]], auth.owner_epoch == train.owner_epoch)
                        for row in train.manifest["components"]],
        )
    return data
