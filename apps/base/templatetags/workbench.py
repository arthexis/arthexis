"""Bounded owner dashboard projection, using existing domain admission."""

from django import template
from django.contrib import admin

from apps.configuration.codec import ConfigurationError
from apps.demand import workspace
from apps.governance.services import GovernanceConflict

register = template.Library()


@register.simple_tag(takes_context=True)
def workbench_overview(context):
    """Never fetch external state or infer execution from reservations."""
    request = context.get("request")
    if request is None or not admin.site.has_permission(request):
        return None
    try:
        return workspace.dashboard(actor=request.user, limit=5)
    except (ConfigurationError, GovernanceConflict):
        return None
