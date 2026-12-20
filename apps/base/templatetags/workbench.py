"""Bounded owner dashboard projection, using existing domain admission."""

from datetime import timezone

from django import template
from django.contrib import admin
from django.utils.dateparse import parse_datetime

from apps.configuration.codec import ConfigurationError
from apps.demand import attention, workbench_queue, workspace
from apps.governance.services import GovernanceConflict

register = template.Library()


@register.simple_tag(takes_context=True)
def workbench_overview(context):
    """Never fetch external state or infer execution from reservations."""
    request = context.get("request")
    if request is None or not admin.site.has_permission(request):
        return None
    try:
        snapshot = workspace.dashboard(actor=request.user, limit=5)
        snapshot["attention"] = attention.overview_attention(actor=request.user)
        return snapshot
    except (ConfigurationError, GovernanceConflict):
        return None


@register.simple_tag(takes_context=True)
def workbench_work(context):
    """Independent read-only work list; legacy workspace inventory is secondary."""
    request = context.get("request")
    if request is None or not admin.site.has_permission(request):
        return None
    try:
        return workbench_queue.overview(actor=request.user)
    except (ConfigurationError, GovernanceConflict):
        return None


@register.filter
def utc_seconds(value):
    """Present imported ISO timestamps in UTC without fractional seconds."""
    if not value:
        return "Unknown"
    stamp = parse_datetime(value)
    return stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
