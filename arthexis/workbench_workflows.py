"""Bounded local workflow index; detailed evidence remains in monitor.snapshot."""
from django.db import transaction
from django.db.models import Exists, OuterRef, Subquery

from apps.configuration.codec import ConfigurationError
from apps.governance.services import authorize
from apps.workflows.models import Execution, Transition, WorkflowInstance
from apps.workflows.monitor import snapshot

PAGE_SIZE = 20
MAX_ID = 2**53 - 1
SCOPES = ("active", "history", "all")


def workflows(*, actor, scope, after_id):
    if type(scope) is not str or scope not in SCOPES:
        raise ConfigurationError("Invalid workflow scope.")
    if type(after_id) is not int or not 0 <= after_id <= MAX_ID:
        raise ConfigurationError("Invalid workflow cursor.")
    with transaction.atomic():
        authorize(actor=actor, operation="workflow.monitor", resource="workspace")
        query = WorkflowInstance.objects.filter(pk__gt=after_id)
        if scope == "active":
            query = query.filter(status="active")
        elif scope == "history":
            query = query.exclude(status="active")
        tail = Transition.objects.filter(instance_id=OuterRef("pk")).order_by("-sequence")
        uncertain = Execution.objects.filter(intent__instance_id=OuterRef("pk"),
                                             state__in=("dispatching", "uncertain"))
        rows = list(query.annotate(
            tail_sequence=Subquery(tail.values("sequence")[:1]),
            tail_step=Subquery(tail.values("target_step")[:1]),
            tail_status=Subquery(tail.values("status")[:1]),
            possible_delivery=Exists(uncertain),
        ).order_by("pk").values("id", "revision_id", "revision__definition__key",
                               "revision__number", "status", "step", "version",
                               "tail_sequence", "tail_step", "tail_status",
                               "possible_delivery")[:PAGE_SIZE + 1])
        for row in rows:
            row["definition"] = row.pop("revision__definition__key")
            row["revision_number"] = row.pop("revision__number")
            row["tail_conflict"] = (
                row.pop("tail_sequence") != row["version"]
                or row.pop("tail_step") != row["step"]
                or row.pop("tail_status") != row["status"]
            )
        return {"scope": scope, "rows": rows[:PAGE_SIZE],
                "next_cursor": rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
                "provider_authority": False}


def workflow_detail(*, actor, instance_id):
    return snapshot(actor=actor, instance_id=instance_id)


def view(request):
    from django import forms
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation
    from arthexis.navigation_query import navigation_query

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    class Filter(forms.Form):
        scope = forms.ChoiceField(required=False, choices=[(s, s) for s in SCOPES])
        after_id = forms.IntegerField(required=False, min_value=0, max_value=MAX_ID)

    try:
        form = Filter(navigation_query(request.GET, Filter.base_fields))
    except ConfigurationError:
        return HttpResponseBadRequest("Invalid workflow page.")
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid workflow page.")
    return render_operation(request, "admin/workbench_workflows.html", {
        "title": "Workflow monitor",
        "snapshot": workflows(actor=request.user, scope=form.cleaned_data["scope"] or "all",
                              after_id=form.cleaned_data["after_id"] or 0),
    })
