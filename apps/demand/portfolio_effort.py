"""Owner estimates are planning evidence, never permission to execute."""

from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph, portfolio
from .models import DependencyWork, PortfolioWorkEstimate
from .products import _int

READINESS = ("unknown", "ready", "blocked", "needs_review")


def _view(row):
    document = row.document
    if (digest(document) != row.digest or document["snapshot_id"] != row.snapshot_id
            or document["work_id"] != row.work_id or document["work_digest"] != row.work.digest
            or document["expected_number"] != row.number - 1):
        raise GovernanceConflict("Work estimate integrity mismatch.")
    return {"estimate_id": row.pk, "number": row.number, "digest": row.digest, **document}


def revise(*, actor, snapshot_id, kind, native_id, expected_number, effort_minutes, readiness,
           reason, command_id):
    _int(snapshot_id)
    _int(native_id)
    _int(expected_number, minimum=0, maximum=2**31-2)
    if kind not in ("issue", "pull") or readiness not in READINESS or type(command_id) is not UUID:
        raise ConfigurationError("Exact native identity and readiness required.")
    if effort_minutes is not None:
        _int(effort_minutes, minimum=0, maximum=1000000)
    reason = graph._text(reason, 240)
    with local_operation(actor=actor, operation="portfolio.effort.revise", resource="portfolio") as auth:
        snapshot, _, _ = portfolio._load(snapshot_id)
        work = DependencyWork.objects.filter(snapshot_id=snapshot.graph_id, kind=kind, native_id=native_id).first()
        if work is None:
            raise ConfigurationError("Work is outside sealed snapshot membership.")
        document = {"snapshot_id": snapshot_id, "work_id": work.pk, "work_digest": work.digest,
                    "kind": kind, "native_id": native_id, "expected_number": expected_number,
                    "effort_minutes": effort_minutes, "readiness": readiness, "reason": reason}
        fingerprint = digest(document)
        prior = PortfolioWorkEstimate.objects.filter(command_id=command_id).first()
        if prior:
            if prior.digest != fingerprint or prior.actor_id != auth.actor_id or prior.owner_epoch != auth.owner_epoch:
                raise GovernanceConflict("Estimate command conflicts.")
            return _view(prior)
        latest = PortfolioWorkEstimate.objects.filter(snapshot=snapshot, work=work).order_by("-number").first()
        if expected_number != (latest.number if latest else 0):
            raise GovernanceConflict("Estimate revision changed.")
        return _view(PortfolioWorkEstimate.objects.create(snapshot=snapshot, work=work,
            number=expected_number+1, document=document, digest=fingerprint, command_id=command_id,
            actor_id=auth.actor_id, owner_epoch=auth.owner_epoch))


def history(*, actor, snapshot_id, kind, native_id, offset=0, limit=20):
    _int(limit, maximum=20)
    _int(native_id)
    if kind not in ("issue", "pull"):
        raise ConfigurationError("Unknown work kind.")
    with local_operation(actor=actor, operation="portfolio.effort.history", resource="portfolio"):
        row, _, _ = portfolio._load(snapshot_id)
        work = DependencyWork.objects.filter(snapshot_id=row.graph_id, kind=kind, native_id=native_id).first()
        if work is None:
            raise ConfigurationError("Unknown sealed work identity.")
        estimates = graph._bounded(PortfolioWorkEstimate.objects.filter(snapshot=row, work=work)
            .select_related("work").order_by("number"), graph.MAX_EDGES)
        return {"snapshot_id": snapshot_id, **graph._page([_view(e) for e in estimates], offset, limit)}


def selected(row, through_id):
    """Explicit watermark yields repeatable historical recommendations and totals."""
    _int(through_id, minimum=0)
    if through_id and not row.work_estimates.filter(pk=through_id).exists():
        raise ConfigurationError("Unknown snapshot estimate watermark.")
    estimates = graph._bounded(row.work_estimates.filter(pk__lte=through_id)
        .select_related("work").order_by("pk"), graph.MAX_EDGES)
    result = {}
    for estimate in estimates:
        if estimate.work.snapshot_id != row.graph_id:
            raise GovernanceConflict("Estimate outside sealed graph.")
        view = _view(estimate)
        result[(view["kind"], view["native_id"])] = view
    return result


def watermark(*, actor, snapshot_id):
    with local_operation(actor=actor, operation="portfolio.effort.watermark", resource="portfolio"):
        row, _, _ = portfolio._load(snapshot_id)
        latest = row.work_estimates.order_by("-pk").values_list("pk", flat=True).first()
        return {"snapshot_id": snapshot_id, "through_id": latest or 0}
