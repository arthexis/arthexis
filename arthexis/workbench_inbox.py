"""Bounded local work inbox. Listing evidence never grants execution authority."""
from django.db.models import Exists, OuterRef, Subquery

from apps.configuration.codec import ConfigurationError
from apps.demand import workspace
from apps.deployments.models import DeploymentPlan, PlanApproval
from apps.governance.services import authorize, local_operation
from apps.workflows.models import Execution, ExecutionEvent

CATEGORIES = ("work", "executions", "approvals")
PAGE_SIZE = 20
MAX_ID = 2**53 - 1
OPEN_STATES = ("queued", "claimed", "dispatching", "uncertain", "accepted", "running")


def _page(query, cursor):
    rows = list(query.filter(pk__gt=cursor).order_by("pk")[:PAGE_SIZE + 1])
    return rows[:PAGE_SIZE], rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None


def inbox(*, actor, category, after_id):
    if type(category) is not str or category not in CATEGORIES:
        raise ConfigurationError("Unknown inbox category.")
    if type(after_id) is not int or not 0 <= after_id <= MAX_ID:
        raise ConfigurationError("Invalid inbox cursor.")
    if category == "work":
        authorize(actor=actor, operation="workbench.inbox.read", resource="workspace")
        snapshot = workspace.dashboard(actor=actor, after_id=after_id, limit=PAGE_SIZE)
        rows = [{
            "id": item["id"], "kind": item["kind"], "title": item["title"],
            "workflow_id": item["workflow_id"], "workflow_definition": item["workflow_definition"],
            "workflow_status": item["workflow_status"], "step": item["step"],
            "reservation_id": item["reservation_id"], "ready": item["ready"],
            "complete": item["complete"], "blockers": item["blockers"],
        } for item in snapshot["demands"]]
        return {"category": category, "rows": rows, "next_cursor": snapshot["next_cursor"],
                "capacity": {"reserved": snapshot["reserved"], "limit": snapshot["limit"],
                             "available": snapshot["available"]}, "provider_authority": False}
    with local_operation(actor=actor, operation="workbench.inbox.read", resource="workspace") as auth:
        if category == "executions":
            tail = ExecutionEvent.objects.filter(execution_id=OuterRef("pk")).order_by("-sequence")
            query = Execution.objects.filter(state__in=OPEN_STATES).annotate(
                ledger_state=Subquery(tail.values("state")[:1]),
                ledger_sequence=Subquery(tail.values("sequence")[:1]),
            ).values("id", "state", "version", "intent__instance_id",
                     "intent__owner_epoch", "ledger_state", "ledger_sequence")
            rows, cursor = _page(query, after_id)
            for row in rows:
                row["workflow_id"] = row.pop("intent__instance_id")
                row["historical_owner"] = row.pop("intent__owner_epoch") != auth.owner_epoch
                row["evidence_conflict"] = (row.pop("ledger_state") != row["state"]
                                             or row["ledger_sequence"] != row["version"])
                row["reconcile_only"] = row["state"] in ("dispatching", "uncertain", "accepted", "running")
        else:
            exact = PlanApproval.objects.filter(plan_id=OuterRef("pk"), digest=OuterRef("digest"),
                owner_epoch=auth.owner_epoch, actor_id=auth.actor_id)
            query = DeploymentPlan.objects.filter(owner_epoch=auth.owner_epoch,
                actor_id=auth.actor_id).annotate(exact_approval=Exists(exact)).filter(
                exact_approval=False).values("id", "package_id", "digest", "created_at")
            rows, cursor = _page(query, after_id)
            for row in rows:
                row["created_at"] = row["created_at"].isoformat()
        return {"category": category, "rows": rows, "next_cursor": cursor,
                "provider_authority": False}


def view(request):
    from django import forms
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    class InboxForm(forms.Form):
        category = forms.ChoiceField(choices=[(k, k) for k in CATEGORIES], required=False)
        after_id = forms.IntegerField(min_value=0, max_value=MAX_ID, required=False)

    form = InboxForm(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid inbox page.")
    result = inbox(actor=request.user, category=form.cleaned_data["category"] or "work",
                   after_id=form.cleaned_data["after_id"] or 0)
    return render_operation(request, "admin/workbench_inbox.html", {
        "title": "Work inbox", "snapshot": result, "categories": CATEGORIES,
    })
