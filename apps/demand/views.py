"""Manual owner workspace. Shared services retain all authorization."""

from uuid import uuid4

from django import forms
from django.http import HttpResponseBadRequest, HttpResponse
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, authorize

from . import workspace
from .github_work import WorkRefreshPending


class PageForm(forms.Form):
    after_id = forms.IntegerField(min_value=0, max_value=2**53 - 1, required=False)
    repository_after_id = forms.IntegerField(min_value=0, required=False)
    repository_id = forms.IntegerField(min_value=1, max_value=2**53 - 1, required=False)


class VersionForm(forms.Form):
    expected_version = forms.IntegerField(min_value=1, max_value=2**53 - 1)


class LimitForm(VersionForm):
    limit = forms.IntegerField(min_value=1, max_value=100)
    reason = forms.CharField(max_length=240, required=False)


class SelectForm(VersionForm):
    demand_id = forms.IntegerField(min_value=1)
    workflow_id = forms.IntegerField(min_value=1)


class DependencyForm(VersionForm):
    demand_id = forms.IntegerField(min_value=1)
    prerequisite_id = forms.IntegerField(min_value=1)
    active = forms.TypedChoiceField(choices=(("yes", "Add"), ("no", "Remove")),
                                   coerce=lambda value: value == "yes")
    reason = forms.CharField(max_length=240, required=False)


class ReserveForm(VersionForm):
    demand_id = forms.IntegerField(min_value=1)
    command_id = forms.UUIDField()
    override_reason = forms.CharField(max_length=240, required=False)


class ReleaseForm(VersionForm):
    reservation_id = forms.IntegerField(min_value=1)
    reason = forms.CharField(max_length=240)


_OPERATIONS = {
    "limit": (LimitForm, workspace.set_limit),
    "select": (SelectForm, workspace.select_workflow),
    "dependency": (DependencyForm, workspace.set_dependency),
    "reserve": (ReserveForm, workspace.reserve),
    "release": (ReleaseForm, workspace.release),
}


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def dashboard(request):
    authorize(actor=request.user, operation="workspace.dashboard", resource="workspace")
    if request.method == "POST":
        # No generic service dispatch or caller-supplied actor identity.
        operation = _OPERATIONS.get(request.POST.get("operation"))
        if operation is None:
            return HttpResponseBadRequest("Unknown workspace operation.")
        form_class, service = operation
        form = form_class(request.POST)
        if not form.is_valid():
            return HttpResponseBadRequest("Invalid workspace operation fields.")
        try:
            service(actor=request.user, **form.cleaned_data)
        except WorkRefreshPending:
            return HttpResponse("Scoped GitHub refresh requested. Resubmit this same form after the collector runs.", status=409)
        except (ConfigurationError, GovernanceConflict):
            return HttpResponse("Workspace operation rejected; refresh and review state.", status=409)
        return redirect("admin:demand-workspace")
    form = PageForm(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid workspace page.")
    try:
        snapshot = workspace.dashboard(
            actor=request.user, after_id=form.cleaned_data["after_id"] or 0,
            repository_after_id=form.cleaned_data["repository_after_id"] or 0,
            repository_id=form.cleaned_data["repository_id"],
        )
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workspace unavailable; refresh.", status=409)
    return render_operation(request, "demand/workspace.html", {
        "snapshot": snapshot, "command_id": str(uuid4()),
        "repository_filter": form.cleaned_data["repository_id"] or "",
        "after_id": form.cleaned_data["after_id"] or 0,
        "repository_after_id": form.cleaned_data["repository_after_id"] or 0,
    })
