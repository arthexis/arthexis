"""Read-only owner archive. Shared services retain all authorization."""

from django import forms
from django.http import HttpResponseBadRequest, HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, authorize

from . import workspace


class PageForm(forms.Form):
    after_id = forms.IntegerField(min_value=0, max_value=2**53 - 1, required=False)
    repository_after_id = forms.IntegerField(min_value=0, required=False)
    repository_id = forms.IntegerField(min_value=1, max_value=2**53 - 1, required=False)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def dashboard(request):
    authorize(actor=request.user, operation="workspace.dashboard", resource="workspace")
    if request.method == "POST":
        return HttpResponse("Workspace planning is retired. Use the repository on GitHub.", status=410)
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
        "snapshot": snapshot,
        "repository_filter": form.cleaned_data["repository_id"] or "",
        "after_id": form.cleaned_data["after_id"] or 0,
        "repository_after_id": form.cleaned_data["repository_after_id"] or 0,
    })
