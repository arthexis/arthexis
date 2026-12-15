"""Owner-only Drive navigation using the same typed contract as MCP."""
from uuid import uuid4

from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize
from . import drive_contract, drive_operations, mausoleum
from .models import Drive, StrategicItem


def call(request, name, **arguments):
    return drive_operations.call(actor=request.user, operation="arthexis_drive_" + name,
                                 arguments=arguments)


@require_http_methods(["GET", "POST"])
def story(request, item_id):
    """Choose an explicitly linked product and workflow for a story."""
    authorize(actor=request.user, operation="drive.preview", resource=f"story-item:{item_id}")
    item = StrategicItem.objects.filter(pk=item_id, kind="story").first()
    if item is None:
        raise Http404
    revision = item.revisions.order_by("-number").first()
    if revision is None:
        raise Http404
    if request.method == "POST":
        try:
            args = loads(request.POST.get("arguments", ""))
            if type(args) is not dict or args.get("story_revision_id") != revision.pk:
                raise ConfigurationError("Story changed.")
            result = call(request, "prepare", **args)
            return redirect("admin:demand-drive-inspect", drive_id=result["drive_id"])
        except (ConfigurationError, GovernanceConflict, TypeError):
            return render_operation(request, "demand/drive.html", {
                "title": "Drive in Chat", "error": "Handoff rejected. Refresh and inspect existing attempts.",
                "story": revision,
            }, status=409)
    choices = []
    refined = mausoleum.refine(actor=request.user, story_id=revision.pk) if revision.lifecycle != "archived" else None
    links = revision.link_sets.order_by("-number").first()
    if links:
        for product in revision.product_links.select_related("product_revision"):
            for link in links.links.filter(kind="workflow").select_related("workflow"):
                ids = dict(story_revision_id=revision.pk, product_revision_id=product.product_revision_id,
                           workflow_instance_id=link.workflow_id)
                try:
                    preview = call(request, "preview", **ids)
                except (ConfigurationError, GovernanceConflict):
                    continue
                choices.append({
                    "product": product.product_revision.name, "workflow": preview["pins"]["workflow_step"],
                    "preview": preview, "arguments": canonical_json({
                        **ids, "expected_context_digest": preview["context_digest"],
                        "expected_sequence": preview["sequence"], "command_id": str(uuid4()),
                        "ttl_seconds": 86400,
                    }),
                })
    return render_operation(request, "demand/drive.html", {
        "title": "Drive in Chat", "story": revision, "choices": choices, "refined": refined,
    })


@require_http_methods(["GET"])
def inspect(request, drive_id):
    """Inspect canonical state and offer a locator only for a current pending handoff."""
    try:
        result = call(request, "inspect", drive_id=str(drive_id))
        page = call(request, "history", drive_id=str(drive_id),
                    after_sequence=int(request.GET.get("after", "0")), limit=3)
    except (ConfigurationError, GovernanceConflict, ValueError):
        raise Http404 from None
    drive = Drive.objects.get(key=drive_id)
    prompt = ""
    if (result["context_current"] and not result["handoff_expired"]
            and not result["checkpoint"] and not result["abandonment"]):
        try:
            call(request, "context", drive_id=str(drive_id), attempt_id=result["handoff"]["attempt_id"],
                 handoff_digest=result["handoff_digest"])
            prompt = drive_contract.launch_prompt(result["handoff"])
        except (ConfigurationError, GovernanceConflict):
            pass
    return render_operation(request, "demand/drive.html", {
        "title": "Inspect Drive", "drive": drive, "result": result, "history": page, "prompt": prompt,
    })


@require_http_methods(["GET", "POST"])
def operations(request):
    """Manual access to closed typed operations, including abandonment."""
    from django import forms

    class DriveForm(forms.Form):
        operation = forms.ChoiceField(choices=[(op.name, op.name) for op in drive_operations.OPERATIONS])
        arguments = forms.CharField(max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 10}))

    form = DriveForm(request.POST if request.method == "POST" else None, initial={"arguments": "{}"})
    result = None
    status = 200
    if request.method == "POST":
        if not form.is_valid():
            status = 400
        else:
            try:
                result = canonical_json(drive_operations.call(
                    actor=request.user, operation=form.cleaned_data["operation"],
                    arguments=loads(form.cleaned_data["arguments"])))
            except ConfigurationError:
                form.add_error("arguments", "Invalid or unavailable Drive operation.")
                status = 400
            except GovernanceConflict:
                form.add_error("arguments", "Conflicting Drive state. Inspect and refresh.")
                status = 409
    return render_operation(request, "admin/demand/product/operations.html", {
        "title": "Drive operations", "catalog_label": "Strategic items",
        "changelist_url_name": "admin:demand_strategicitem_changelist", "form": form,
        "result": result, "catalog": ("[" + ",\n".join(canonical_json(op.declaration())
                                for op in drive_operations.OPERATIONS) + "]"),
    }, status=status)
