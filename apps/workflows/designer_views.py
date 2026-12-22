"""Owner-only archive for bookmarked definition and revision evidence."""

from django import forms
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation

from apps.configuration.codec import ConfigurationError, canonical_json
from apps.governance.services import GovernanceConflict, authorize, local_operation

from . import designer
from .models import WorkflowDefinition, WorkflowRevision


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def index(request):
    authorize(actor=request.user, operation="designer.index", resource="workflows")
    if request.method == "POST":
        return HttpResponse("Workflow creation has been retired.", status=410)
    form = forms.IntegerField(min_value=0, max_value=2**53 - 1, required=False)
    try:
        cursor = form.clean(request.GET.get("after", "")) or 0
    except forms.ValidationError:
        return HttpResponseBadRequest("Invalid cursor.")
    with local_operation(actor=request.user, operation="designer.index", resource="workflows"):
        rows = list(WorkflowDefinition.objects.filter(pk__gt=cursor).order_by("pk").values(
            "id", "key", "latest_revision",
        )[:51])
    return render_operation(request, "workflows/designer_index.html", {
        "rows": rows[:50], "next_cursor": rows[49]["id"] if len(rows) > 50 else None,
    })


def _render(request, definition_id):
    data = designer.describe(actor=request.user, definition_id=definition_id)
    with local_operation(actor=request.user, operation="designer.revisions", resource=f"workflow:{definition_id}"):
        revisions = list(WorkflowRevision.objects.filter(definition_id=definition_id).order_by("-number").values(
            "id", "number", "digest",
        )[:50])
    return render_operation(request, "workflows/designer.html", {
        "data": data, "document": canonical_json(data["graph"]),
        "coordinates": canonical_json(data["layout"]),
        "revisions": revisions,
    })


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def edit(request, definition_id):
    authorize(actor=request.user, operation="designer.describe", resource=f"workflow:{definition_id}")
    if request.method == "POST":
        return HttpResponse("The workflow designer is now read-only.", status=410)
    try:
        return _render(request, definition_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Workflow evidence unavailable.", status=409)
