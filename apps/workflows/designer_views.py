"""Owner-only manual designer; mutations use the shared service contracts."""

from django import forms
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation

from apps.configuration.codec import ConfigurationError, loads
from apps.governance.services import GovernanceConflict, authorize, local_operation

from . import definitions, designer, services
from .models import WorkflowDefinition


class CreateForm(forms.Form):
    key = forms.SlugField(max_length=80)
    document = forms.CharField(max_length=128 * 1024)
    format = forms.ChoiceField(choices=(("json", "JSON"), ("yaml", "YAML")))


class VersionForm(forms.Form):
    expected_version = forms.IntegerField(min_value=1, max_value=2**53 - 1)


class DocumentForm(VersionForm):
    document = forms.CharField(max_length=128 * 1024)
    format = forms.ChoiceField(choices=(("json", "JSON"), ("yaml", "YAML")))


class LayoutForm(forms.Form):
    expected_digest = forms.CharField(min_length=64, max_length=64)
    expected_version = forms.IntegerField(min_value=0, max_value=2**53 - 1)
    coordinates = forms.CharField(max_length=128 * 1024)


class DiffForm(forms.Form):
    revision_number = forms.IntegerField(min_value=1, max_value=2**53 - 1)


class StartForm(forms.Form):
    revision_id = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    subject_id = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    expected_subject_version = forms.IntegerField(min_value=1, max_value=2**53 - 1)
    command_id = forms.UUIDField()


class SimulationForm(StartForm):
    choices = forms.CharField(max_length=128 * 1024)


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def index(request):
    authorize(actor=request.user, operation="designer.index", resource="workflows")
    if request.method == "POST":
        form = CreateForm(request.POST)
        if not form.is_valid():
            return HttpResponseBadRequest("Invalid definition fields.")
        data = form.cleaned_data
        try:
            row = definitions.create_definition(actor=request.user, key=data["key"],
                                                graph=loads(data["document"], format=data["format"]))
        except (ConfigurationError, GovernanceConflict):
            return HttpResponse("Definition rejected.", status=409)
        return redirect("admin:workflow-designer", definition_id=row.pk)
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


def _render(request, definition_id, result=None):
    from uuid import uuid4
    from apps.configuration.codec import canonical_json
    from .models import WorkflowRevision

    data = designer.describe(actor=request.user, definition_id=definition_id)
    with local_operation(actor=request.user, operation="designer.revisions", resource=f"workflow:{definition_id}"):
        revisions = list(WorkflowRevision.objects.filter(definition_id=definition_id).order_by("-number").values(
            "id", "number", "digest",
        )[:50])
    return render_operation(request, "workflows/designer.html", {
        "data": data, "document": canonical_json(data["graph"]),
        "coordinates": canonical_json(data["layout"]), "result": result,
        "revisions": revisions, "command_id": str(uuid4()),
    })


@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def edit(request, definition_id):
    authorize(actor=request.user, operation="designer.describe", resource=f"workflow:{definition_id}")
    try:
        if request.method == "GET":
            return _render(request, definition_id)
        operation = request.POST.get("operation")
        forms_by_operation = {
            "document": DocumentForm, "layout": LayoutForm, "review": VersionForm,
            "publish": VersionForm, "diff": DiffForm, "simulate": SimulationForm, "start": StartForm,
        }
        form_class = forms_by_operation.get(operation)
        if form_class is None:
            return HttpResponseBadRequest("Unknown operation.")
        form = form_class(request.POST)
        if not form.is_valid():
            return HttpResponseBadRequest("Invalid designer fields.")
        args = form.cleaned_data
        base = {"actor": request.user, "definition_id": definition_id}
        if operation == "document":
            designer.save_document(**base, **args)
        elif operation == "layout":
            args["coordinates"] = loads(args["coordinates"])
            designer.save_layout(**base, **args)
        elif operation == "review":
            definitions.review_draft(**base, **args)
        elif operation == "publish":
            definitions.publish_draft(**base, **args)
        elif operation == "diff":
            return _render(request, definition_id, designer.semantic_diff(**base, **args))
        elif operation == "start":
            from .models import WorkflowRevision

            if not WorkflowRevision.objects.filter(pk=args["revision_id"], definition_id=definition_id).exists():
                raise ConfigurationError("Revision outside selected definition.")
            receipt = services.start(actor=request.user, **args)
            return redirect("admin:workflow-monitor", instance_id=receipt.instance_id)
        elif operation == "simulate":
            args["choices"] = loads(args["choices"])
            receipt = designer.simulate(actor=request.user, **args)
            return _render(request, definition_id, designer.replay(actor=request.user, receipt_id=receipt.pk))
        return redirect("admin:workflow-designer", definition_id=definition_id)
    except (ConfigurationError, GovernanceConflict):
        return HttpResponse("Designer operation rejected; refresh and verify the graph or evidence.", status=409)
