"""Local infrastructure registry and simulated deployment evidence, not fleet authority."""
from django.db.models import Exists, OuterRef

from apps.configuration.codec import ConfigurationError
from apps.deployments import services
from apps.deployments.models import DeploymentDecision, DeploymentPlan, PlanApproval
from apps.governance.services import local_operation
from apps.nodes.models import Node

PAGE_SIZE = 20
MAX_ID = 2**53 - 1
SCOPES = ("nodes", "plans")


def infrastructure(*, actor, scope, after_id):
    if type(scope) is not str or scope not in SCOPES:
        raise ConfigurationError("Invalid infrastructure scope.")
    if type(after_id) is not int or not 0 <= after_id <= MAX_ID:
        raise ConfigurationError("Invalid infrastructure cursor.")
    with local_operation(actor=actor, operation="workbench.infrastructure.list", resource="workspace"):
        if scope == "nodes":
            query = Node.objects.values("id", "identifier", "display_name", "role", "active")
        else:
            approval = PlanApproval.objects.filter(plan_id=OuterRef("pk"))
            query = DeploymentPlan.objects.annotate(recorded_approval=Exists(approval)).values(
                "id", "package_id", "digest", "owner_epoch", "recorded_approval",
            )
        rows = list(query.filter(pk__gt=after_id).order_by("pk")[:PAGE_SIZE + 1])
        return {"scope": scope, "rows": rows[:PAGE_SIZE],
                "next_cursor": rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
                "provider_authority": False, "live_health": False}


def deployment_detail(*, actor, plan_id):
    with local_operation(actor=actor, operation="workbench.infrastructure.detail", resource="workspace"):
        data = services.inspect(actor=actor, plan_id=plan_id)
        rows = list(DeploymentDecision.objects.filter(plan_id=plan_id).order_by("-pk").values(
            "id", "execution_id", "kind", "digest", "owner_epoch",
        )[:PAGE_SIZE + 1])
        data["decisions"] = rows[:PAGE_SIZE]
        data["more_decisions"] = len(rows) > PAGE_SIZE
        data["provider_authority"] = False
        data["evidence_kind"] = "fixture"
        return data


def view(request):
    from django import forms
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    class Filter(forms.Form):
        scope = forms.ChoiceField(required=False, choices=[(s, s) for s in SCOPES])
        after_id = forms.IntegerField(required=False, min_value=0, max_value=MAX_ID)

    form = Filter(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid infrastructure page.")
    return render_operation(request, "admin/workbench_infrastructure.html", {
        "title": "Registry and deployment archive",
        "snapshot": infrastructure(actor=request.user, scope=form.cleaned_data["scope"] or "nodes",
                                   after_id=form.cleaned_data["after_id"] or 0),
    })


def detail_view(request, plan_id):
    from django.http import HttpResponse, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    try:
        data = deployment_detail(actor=request.user, plan_id=plan_id)
    except ConfigurationError:
        return HttpResponse("Deployment evidence unavailable or inconsistent.", status=409)
    return render_operation(request, "admin/workbench_deployment_detail.html", {
        "title": f"Archived deployment plan #{plan_id}", "snapshot": data,
    })
