"""Owner-only manual context export; no MCP route."""

from django.http import HttpResponseBadRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, authorize

from .context import export_context


@never_cache
@require_GET
def context_export(request, kind, resource_id):
    authorize(actor=request.user, operation="context.export", resource="context")
    try:
        envelope = export_context(actor=request.user, kind=kind, resource_id=resource_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponseBadRequest("Context unavailable.")
    response = JsonResponse(envelope)
    response["Content-Disposition"] = 'attachment; filename="arthexis-context.json"'
    return response
