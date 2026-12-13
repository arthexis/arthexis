"""Owner-only projection of existing development package evidence."""

from django.db.models import OuterRef, Subquery

from apps.configuration.codec import ConfigurationError
from apps.demand import changes
from apps.demand.models import Package, PackageDecision, PullRequest
from apps.deployments.models import DeploymentPlan
from apps.governance.services import local_operation

PAGE_SIZE = 20
MAX_ID = 2**53 - 1


def packages(*, actor, after_id):
    if type(after_id) is not int or not 0 <= after_id <= MAX_ID:
        raise ConfigurationError("Invalid package cursor.")
    with local_operation(actor=actor, operation="workbench.packages.list", resource="packages"):
        last = PackageDecision.objects.filter(package_id=OuterRef("pk")).order_by("-sequence")
        rows = list(Package.objects.filter(pk__gt=after_id).annotate(
            recorded_decision=Subquery(last.values("kind")[:1]),
            decision_sequence=Subquery(last.values("sequence")[:1]),
        ).order_by("pk").values("id", "demand_id", "version", "recorded_decision",
                               "decision_sequence")[:PAGE_SIZE + 1])
        return {"rows": rows[:PAGE_SIZE],
                "next_cursor": rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None,
                "provider_authority": False}


def package_detail(*, actor, package_id):
    with local_operation(actor=actor, operation="workbench.packages.detail", resource="packages"):
        data = changes.preview(actor=actor, package_id=package_id)
        # Keep the canonical decision digest only in the canonical approval operation.
        data.pop("approval_digest")
        ids = {pull["id"] for line in data["evidence"]["lines"] for pull in line["pulls"]}
        references = {r["id"]: r for r in PullRequest.objects.filter(pk__in=ids).values(
            "id", "number", "repository__name", "latest__source_time")}
        for line in data["evidence"]["lines"]:
            for pull in line["pulls"]:
                ref = references[pull["id"]]
                pull["number"] = ref["number"]
                pull["repository_name"] = ref["repository__name"]
                pull["observed_at"] = ref["latest__source_time"].isoformat()
        plans = list(DeploymentPlan.objects.filter(package_id=package_id).order_by("-pk").values(
            "id", "digest", "owner_epoch")[:PAGE_SIZE + 1])
        data["deployment_plans"] = plans[:PAGE_SIZE]
        data["more_deployment_plans"] = len(plans) > PAGE_SIZE
        data["provider_authority"] = False
        return data


def catalog_view(request):
    from django import forms
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    class Cursor(forms.Form):
        after_id = forms.IntegerField(required=False, min_value=0, max_value=MAX_ID)

    form = Cursor(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid package page.")
    return render_operation(request, "admin/workbench_packages.html", {
        "title": "Development packages",
        "snapshot": packages(actor=request.user, after_id=form.cleaned_data["after_id"] or 0),
    })


def detail_view(request, package_id):
    from django.http import HttpResponse, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    try:
        data = package_detail(actor=request.user, package_id=package_id)
    except ConfigurationError:
        return HttpResponse("Package evidence unavailable or inconsistent.", status=409)
    return render_operation(request, "admin/workbench_package_detail.html", {
        "title": f"Development package #{package_id}", "snapshot": data,
    })
