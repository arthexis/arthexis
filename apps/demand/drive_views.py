"""Owner-only Drive navigation using the same typed contract as MCP."""
from uuid import uuid4

from django import forms
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation
from arthexis.navigation_query import navigation_query
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize
from . import drive_contract, drive_operations, issue_drive_source, workbench_queue
from .models import Drive, IssueDriveBinding, IssueDriveSourceRequest, StrategicItem


def call(request, name, **arguments):
    return drive_operations.call(actor=request.user, operation="arthexis_drive_" + name,
                                 arguments=arguments)


def _story_source(item_id, epoch):
    """Recorded source information for review, not native admission."""
    binding = (IssueDriveBinding.objects.filter(story_revision__item_id=item_id, owner_epoch=epoch)
               .select_related("source__repository").order_by("-pk").first())
    if binding is None:
        return {}
    source = binding.source
    status = (IssueDriveSourceRequest.objects.filter(repository=source.repository,
              number=source.number, owner_epoch=epoch).values_list("status", flat=True).first())
    return {"issue_locator": f"{source.repository.name}#{source.number}", "issue_source_status": status}


@require_http_methods(["GET", "POST"])
def story(request, item_id):
    """Choose an eligible handoff or explicitly review a non-launchable story."""
    auth = authorize(actor=request.user, operation="drive.preview", resource=f"story-item:{item_id}")
    item = StrategicItem.objects.filter(pk=item_id, kind="story").first()
    if item is None:
        raise Http404
    revision = item.revisions.order_by("-number").first()
    if revision is None:
        raise Http404
    error, status = "", 200
    if request.method == "POST":
        try:
            args = loads(request.POST.get("arguments", ""))
            if type(args) is not dict or args.get("story_revision_id") != revision.pk:
                raise ConfigurationError("Story changed.")
            result = call(request, "prepare", **args)
            return redirect("admin:demand-drive-inspect", drive_id=result["drive_id"])
        except (ConfigurationError, GovernanceConflict, TypeError):
            error, status = "Handoff rejected. Review current source/context and existing attempts.", 409
    choices = []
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
    source = _story_source(item_id, auth.owner_epoch)
    history = []
    if not choices:
        history = list(Drive.objects.filter(story=item, attempts__owner_epoch=auth.owner_epoch)
                       .distinct().order_by("-pk")[:8])
    title = "Prepare or review a Drive" if choices else "Story review"
    if not choices and source.get("issue_source_status") == "closed":
        title = "Story review — recorded closed issue"
    return render_operation(request, "demand/drive.html", {
        "title": title,
        "story": revision, "choices": choices, "historical_drives": history,
        "error": error, **source,
    }, status=status)


@require_http_methods(["GET"])
def inspect(request, drive_id):
    """Inspect canonical state and offer a locator only for a current pending handoff."""
    try:
        query = navigation_query(request.GET, {"after"})
    except ConfigurationError:
        return HttpResponseBadRequest("Invalid Drive history filters.")
    cursor = query.get("after", "0")
    if not cursor.isascii() or not cursor.isdecimal() or len(cursor) > len(str(drive_contract.MAX_REVISION)):
        return HttpResponseBadRequest("Invalid Drive history cursor.")
    after = int(cursor)
    if after > drive_contract.MAX_REVISION:
        return HttpResponseBadRequest("Invalid Drive history cursor.")
    try:
        result = call(request, "inspect", drive_id=str(drive_id))
        page = call(request, "history", drive_id=str(drive_id),
                    after_sequence=after, limit=3)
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
        **_story_source(drive.story_id, result["handoff"]["owner_epoch"]),
    })


@require_http_methods(["GET", "POST"])
def operations(request):
    """Advanced manual access to closed typed operations, including abandonment."""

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
                operation = form.cleaned_data["operation"]
                arguments = loads(form.cleaned_data["arguments"])
                result = canonical_json(drive_operations.call(
                    actor=request.user, operation=operation, arguments=arguments))
            except ConfigurationError:
                form.add_error("arguments", "Invalid or unavailable Drive operation. Check the selected schema.")
                status = 400
            except GovernanceConflict:
                form.add_error("arguments", "Conflicting Drive state. Inspect and refresh.")
                status = 409
    return render_operation(request, "demand/drive_operations.html", {
        "title": "Drive operations (advanced)", "form": form,
        "show_advanced": request.method == "POST",
        "result": result, "catalog": ("[" + ",\n".join(canonical_json(op.declaration())
                                for op in drive_operations.OPERATIONS) + "]"),
    }, status=status)


@require_http_methods(["GET", "POST"])
def issue_review(request):
    """Keep old owner links readable without queuing or preparing work."""
    auth = authorize(actor=request.user, operation="drive.issue.preview", resource="catalog")
    context = {"title": "GitHub issue history"}
    locator = request.GET.get("locator", "")
    if request.method == "POST":
        return render_operation(request, "demand/issue_review.html", context, status=410)
    if locator:
        try:
            repo, number = issue_drive_source.repository(locator)
        except (ConfigurationError, GovernanceConflict):
            raise Http404 from None
        context["github_url"] = f"https://github.com/{repo.name}/issues/{number}"
        binding = IssueDriveBinding.objects.filter(
            source__repository=repo, source__number=number,
            owner_epoch=auth.owner_epoch).order_by("-pk").first()
        if binding:
            context["existing_drive_id"] = Drive.objects.filter(
                story__revisions__pk=binding.story_revision_id,
                attempts__owner_epoch=auth.owner_epoch,
                workflow_id=binding.workflow_id,
            ).order_by("pk").values_list("key", flat=True).first()
    return render_operation(request, "demand/issue_review.html", context)


@require_http_methods(["GET"])
def ongoing(request):
    """Review all eligible ongoing Drives without expanding the dashboard budget."""
    closure_review = request.GET.get("view") == "closure"
    result = workbench_queue.ongoing_page(actor=request.user, page=request.GET.get("page", 1),
                                          closure_review=closure_review)
    return render_operation(request, "demand/ongoing_drives.html", {
        "title": "Recorded closure review" if closure_review else "Ongoing Drives",
        "page": result, "closure_review": closure_review,
    })
