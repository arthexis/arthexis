"""Manual owner-only workflow monitor, with an accessible initial snapshot."""

from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict

from .monitor import snapshot


@never_cache
@require_GET
def workflow_monitor(request, instance_id):
    try:
        state = snapshot(actor=request.user, instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workflow monitor unavailable; refresh.", status=409)
    return render(request, "workflows/monitor.html", {"snapshot": state})
