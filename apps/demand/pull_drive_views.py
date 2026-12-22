"""Owner-only, read-only PR handoff; no provider or Drive mutation."""
from django.http import Http404
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.governance.services import authorize
from arthexis.admin_site import render_operation

from . import workbench_delivery, workbench_queue


@require_GET
def review(request, pull_id):
    auth = authorize(actor=request.user, operation="drive.preview", resource=f"pull:{pull_id}")
    now = timezone.now()
    row = workbench_queue.open_pulls(now).select_related("repository").filter(pk=pull_id).first()
    if row is None:
        raise Http404("No current in-scope open PR observation.")
    pull = workbench_queue._native(row, "pull")
    if pull is None:
        raise Http404
    workbench_delivery.annotate_pulls(epoch=auth.owner_epoch, now=now, pulls=[pull])
    return render_operation(request, "demand/pull_review.html", {
        "title": "Pull request evidence", "pull": pull,
    })
