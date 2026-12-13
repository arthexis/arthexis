"""Bounded owner search over reviewed metadata and navigation targets."""
from django.db import transaction
from django.urls import reverse

from apps.configuration.codec import ConfigurationError
from apps.demand.models import DemandItem, Package, Repository
from apps.deployments.models import DeploymentPlan
from apps.governance.services import authorize
from apps.nodes.models import Node
from apps.workflows.models import WorkflowInstance

MAX_QUERY = 80
LIMIT = 5
MAX_ID = 2**53 - 1
NAVIGATION = (
    ("Overview", "admin:index"),
    ("Work inbox", "admin:workbench-inbox"),
    ("Development workspace", "admin:demand-workspace"),
    ("Development packages", "admin:workbench-packages"),
    ("Products", "admin:demand_product_operations"),
    ("Workflow monitor", "admin:workbench-workflows"),
    ("Workflow designer", "admin:workflow-designer-index"),
    ("Strategic portfolio", "admin:demand_strategicitem_operations"),
    ("Dependencies", "admin:demand_dependencysnapshot_operations"),
    ("Infrastructure and deployments", "admin:workbench-infrastructure"),
    ("Operations and capabilities", "admin:capability-inventory"),
    ("Mail configuration", "admin:mail-providers"),
)


def _group(kind, query, fields, label, route, args):
    rows = list(query.order_by("pk").values(*fields)[:LIMIT + 1])
    return {"kind": kind, "more": len(rows) > LIMIT, "rows": [
        {"id": row["id"], "label": label(row), "url": reverse(route, args=args(row))}
        for row in rows[:LIMIT]
    ]}


def search(*, actor, query):
    if type(query) is not str or len(query) > MAX_QUERY or any(not c.isprintable() for c in query):
        raise ConfigurationError("Invalid search query.")
    term = query.strip()
    with transaction.atomic():
        authorize(actor=actor, operation="workbench.search", resource="workspace")
        nav = [{"label": label, "url": reverse(route)} for label, route in NAVIGATION
               if not term or term.casefold() in label.casefold()]
        groups = []
        if term:
            groups.append(_group("Repositories", Repository.objects.filter(name__icontains=term),
                ("id", "name"), lambda r: r["name"], "admin:context-export",
                lambda r: ("repository", r["id"])))
            groups.append(_group("Nodes", Node.objects.filter(identifier__icontains=term),
                ("id", "identifier"), lambda r: r["identifier"], "admin:workbench-infrastructure",
                lambda r: ()))
            groups.append(_group("Workflows", WorkflowInstance.objects.filter(
                revision__definition__key__icontains=term), ("id", "revision__definition__key"),
                lambda r: f'{r["revision__definition__key"]} #{r["id"]}',
                "admin:workflow-monitor", lambda r: (r["id"],)))
            if term.isascii() and term.isdecimal() and len(term) <= 16 and 1 <= int(term) <= MAX_ID:
                pk = int(term)
                for kind, model, route, args in (
                    ("Requests", DemandItem, "admin:context-export", lambda r: ("demand", r["id"])),
                    ("Packages", Package, "admin:workbench-package-detail", lambda r: (r["id"],)),
                    ("Workflow IDs", WorkflowInstance, "admin:workflow-monitor", lambda r: (r["id"],)),
                    ("Deployment plans", DeploymentPlan, "admin:workbench-deployment-detail", lambda r: (r["id"],)),
                ):
                    groups.append(_group(kind, model.objects.filter(pk=pk), ("id",),
                        lambda r: f'#{r["id"]}', route, args))
        return {"navigation": nav, "groups": groups, "provider_authority": False}


def view(request):
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    if set(request.GET) - {"q"} or len(request.GET.getlist("q")) > 1:
        return HttpResponseBadRequest("Invalid search.")
    term = request.GET.get("q", "")
    try:
        data = search(actor=request.user, query=term)
    except ConfigurationError:
        return HttpResponseBadRequest("Invalid search.")
    return render_operation(request, "admin/workbench_search.html", {
        "title": "Search Workbench", "query": term, "snapshot": data,
    })
