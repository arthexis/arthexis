"""Manual owner-only workflow monitor, with an accessible initial snapshot."""

from uuid import uuid4

from django import forms
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from arthexis.admin_site import render_operation

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, authorize

from . import live, services

from .monitor import snapshot


@never_cache
@require_GET
def workflow_monitor(request, instance_id):
    try:
        state = snapshot(actor=request.user, instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workflow monitor unavailable; refresh.", status=409)
    return render_operation(request, "workflows/monitor.html", {"snapshot": state})


class PreviewForm(forms.Form):
    operation = forms.ChoiceField(choices=[(value, value) for value in ("open", "settle", "route", "cancel")])
    outcome = forms.CharField(max_length=80, required=False, strip=False)


class CommitForm(PreviewForm):
    expected_version = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    expected_subject_version = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    approval_digest = forms.CharField(min_length=64, max_length=64)
    command_id = forms.UUIDField()


@never_cache
@csrf_protect
@require_POST
def workflow_command(request, instance_id):
    """Explicit preview and confirmation; no dispatch from browser monitor."""
    authorize(actor=request.user, operation="workflow.command", resource=f"workflow-instance:{instance_id}")
    phase = request.POST.get("phase")
    form = PreviewForm(request.POST) if phase == "preview" else CommitForm(request.POST)
    if phase not in ("preview", "commit") or not form.is_valid():
        return HttpResponseBadRequest("Invalid workflow command.")
    try:
        data = form.cleaned_data
        state = snapshot(actor=request.user, instance_id=instance_id)
        advanced = "groups" in state
        base = {"actor": request.user, "instance_id": instance_id}
        if not advanced and data["operation"] != "route":
            raise ConfigurationError("Sequential workflows require a named route.")
        if phase == "preview":
            view = (live.preview(**base, **data) if advanced else
                    services.preview_transition(**base, outcome=data["outcome"]))
            return render_operation(request, "workflows/command.html", {
                "instance_id": instance_id, "operation": data["operation"], "outcome": data["outcome"],
                "preview": view, "command_id": str(uuid4()),
            })
        if advanced:
            live.command(**base, **data)
        else:
            data.pop("operation")
            services.transition(**base, **data)
        return redirect("admin:workflow-monitor", instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workflow command rejected; refresh and reconcile.", status=409)
