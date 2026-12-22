"""Owner estimates are planning evidence, never permission to execute."""

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import GovernanceConflict, local_operation

from . import dependency_graph as graph, portfolio
from .models import DependencyWork, PortfolioWorkEstimate
from .products import _int


def _view(row):
    document = row.document
    if (digest(document) != row.digest or document["snapshot_id"] != row.snapshot_id
            or document["work_id"] != row.work_id or document["work_digest"] != row.work.digest
            or document["expected_number"] != row.number - 1):
        raise GovernanceConflict("Work estimate integrity mismatch.")
    return {"estimate_id": row.pk, "number": row.number, "digest": row.digest, **document}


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


def watermark(*, actor, snapshot_id):
    with local_operation(actor=actor, operation="portfolio.effort.watermark", resource="portfolio"):
        row, _, _ = portfolio._load(snapshot_id)
        latest = row.work_estimates.order_by("-pk").values_list("pk", flat=True).first()
        return {"snapshot_id": snapshot_id, "through_id": latest or 0}
