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

from .models import WorkflowRevision
from .monitor import snapshot


@never_cache
@require_GET
def workflow_monitor(request, instance_id):
    try:
        state = snapshot(actor=request.user, instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workflow monitor unavailable; refresh.", status=409)
    definition = WorkflowRevision.objects.filter(pk=state["revision_id"]).values_list(
        "definition__key", flat=True,
    ).first()
    title = f"{definition} #{instance_id} · Workflow" if definition else f"Workflow #{instance_id}"
    return render_operation(request, "workflows/monitor.html", {"snapshot": state, "title": title})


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


class ObservationForm(forms.Form):
    occurrence = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    document = forms.CharField(max_length=4096, widget=forms.Textarea)
    expected_digest = forms.CharField(max_length=64, required=False)


@never_cache
@csrf_protect
@require_POST
def external_observation(request, instance_id):
    """Explicit owner preview/commit of a normalized attested snapshot."""
    from apps.configuration.codec import canonical_json, loads

    from . import external_observations as external

    authorize(actor=request.user, operation="workflow.external.import", resource=f"workflow-instance:{instance_id}")
    phase = request.POST.get("phase")
    form = ObservationForm(request.POST)
    if phase not in ("preview", "commit") or not form.is_valid():
        return HttpResponseBadRequest("Invalid observation form.")
    try:
        args = {"actor": request.user, "instance_id": instance_id,
                "occurrence": form.cleaned_data["occurrence"], "document": loads(form.cleaned_data["document"])}
        if phase == "preview":
            view = external.preview(**args)
            return render_operation(request, "workflows/observation.html", {
                "instance_id": instance_id, "occurrence": args["occurrence"],
                "document": canonical_json(args["document"]), "preview": view,
            })
        external.commit(**args, expected_digest=form.cleaned_data["expected_digest"])
        return redirect("admin:workflow-monitor", instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("External observation rejected; refresh and reconcile.", status=409)


@never_cache
@csrf_protect
@require_POST
def failure_recovery(request, instance_id):
    """Review a fix, without changing workflow history or starting a task."""
    from . import failure_recovery as recovery

    authorize(actor=request.user, operation="workflow.failure.recover", resource=f"workflow-instance:{instance_id}")

    class RecoveryForm(forms.Form):
        execution_id = forms.IntegerField(min_value=1, max_value=2**53 - 1)
        correction = forms.ChoiceField(choices=[(item, item) for item in recovery.CORRECTIONS])
        reference = forms.CharField(max_length=160, required=False)
        expected_digest = forms.CharField(max_length=64, required=False)

    phase = request.POST.get("phase")
    form = RecoveryForm(request.POST)
    if phase not in ("preview", "commit") or not form.is_valid():
        return HttpResponseBadRequest("Invalid recovery form.")
    try:
        data = form.cleaned_data
        expected = data.pop("expected_digest")
        args = {"actor": request.user, "instance_id": instance_id, **data}
        if phase == "preview":
            view = recovery.preview(**args)
            return render_operation(request, "workflows/recovery.html", {"preview": view})
        recovery.commit(**args, expected_digest=expected)
        return redirect("admin:workflow-monitor", instance_id=instance_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Recovery rejected; refresh and reconcile.", status=409)
