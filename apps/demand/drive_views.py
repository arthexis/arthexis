"""Owner-only Drive navigation using the same typed contract as MCP."""
from urllib.parse import urlencode
from uuid import uuid4

from django import forms
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods
from django.urls import reverse

from arthexis.admin_site import render_operation
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize
from . import drive_contract, drive_operations, issue_drive_source, workbench_queue
from .models import Drive, IssueDriveBinding, IssueDriveSourceRequest, ProductRevision, StrategicItem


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
                if (operation == "arthexis_drive_issue_lookup" and
                        (not isinstance(arguments, dict) or not isinstance(arguments.get("locator"), str)
                         or not arguments["locator"].strip())):
                    form.add_error("arguments", "An issue locator is required. Use Review a GitHub issue above, "
                                   "or provide a locator in the exact arguments.")
                    status = 400
                else:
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


class IssueReviewForm(forms.Form):
    locator = forms.CharField(max_length=240, label="GitHub issue URL or owner/repository#number")


class IssueStartForm(IssueReviewForm):
    source_digest = forms.RegexField(r"^[a-f0-9]{64}$", widget=forms.HiddenInput)
    command_id = forms.UUIDField(widget=forms.HiddenInput)
    product_revision_id = forms.IntegerField(required=False, min_value=1)
    criteria = forms.CharField(widget=forms.Textarea(attrs={"rows": 4}), max_length=16000)
    constraints = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), max_length=16000,
                                  required=False)

    def clean(self):
        values = super().clean()
        for key in ("criteria", "constraints"):
            if key in values:
                entries = [line.strip() for line in values[key].splitlines() if line.strip()]
                if len(entries) > 64 or any(len(entry) > 500 for entry in entries):
                    self.add_error(key, "Use at most 64 lines, each at most 500 characters.")
                elif key == "criteria" and not entries:
                    self.add_error(key, "Record at least one reviewed acceptance criterion.")
                else:
                    values[key] = entries
        return values


@require_http_methods(["GET", "POST"])
def issue_review(request):
    """Owner-selected issue lookup and explicit reviewed handoff; GET never queues work."""
    auth = authorize(actor=request.user, operation="drive.issue.preview", resource="catalog")
    locator = request.GET.get("locator", "")
    error = ""
    status_code = 200
    if request.method == "POST":
        operation = request.POST.get("operation")
        if operation not in ("lookup", "start"):
            return HttpResponseBadRequest("Unknown issue review operation.")
        form = (IssueReviewForm(request.POST) if operation == "lookup" else IssueStartForm(request.POST))
        if not form.is_valid():
            return render_operation(request, "demand/issue_review.html", {
                "title": "Review GitHub issue", "locator": request.POST.get("locator", ""),
                "error": "Invalid fields. Review the issue again before starting.",
            }, status=400)
        locator = form.cleaned_data["locator"]
        try:
            if operation == "lookup":
                call(request, "issue_lookup", locator=locator)
                return redirect(reverse("admin:demand-drive-issue") + "?" + urlencode({"locator": locator}))
            args = {**form.cleaned_data, "command_id": str(form.cleaned_data["command_id"])}
            result = call(request, "issue_start", **args, feature_id=None, execution_mode="automatic")
            return redirect("admin:demand-drive-inspect", drive_id=result["drive_id"])
        except (ConfigurationError, GovernanceConflict):
            error = "Issue review or start rejected. Refresh the exact source and inspect any existing Drive."
            status_code = 409

    source_status, preview, products, existing_drive_id = "", None, [], None
    if locator:
        try:
            repo, number = issue_drive_source.repository(locator)
            locator = f"{repo.name}#{number}"
            source = IssueDriveSourceRequest.objects.filter(repository=repo, number=number,
                owner_epoch=auth.owner_epoch).select_related("source").first()
            source_status = source.status if source else "not requested"
            if source and source.status == "open" and source.source_id:
                try:
                    preview = call(request, "issue_preview", locator=locator, source_digest=source.source.digest)
                except (ConfigurationError, GovernanceConflict):
                    source_status = "refresh required"
                if preview:
                    products = list(ProductRevision.objects.filter(pk__in=preview["product_revision_ids"])
                                    .order_by("name", "pk"))
                    if preview["story_revision_id"]:
                        existing_drive_id = Drive.objects.filter(
                            story__revisions__pk=preview["story_revision_id"],
                            attempts__owner_epoch=auth.owner_epoch,
                            workflow_id=preview["workflow_instance_id"],
                        ).order_by("pk").values_list("key", flat=True).first()
        except (ConfigurationError, GovernanceConflict):
            error = "Issue is outside the admitted catalog or has an invalid locator."
            status_code = 400
    return render_operation(request, "demand/issue_review.html", {
        "title": "Review GitHub issue", "locator": locator, "source_status": source_status,
        "preview": preview, "products": products, "existing_drive_id": existing_drive_id,
        "command_id": str(uuid4()), "error": error,
        "body_admitted": bool(preview and 0 < len(preview["source"]["body"].strip()) <= 4000),
    }, status=status_code)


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
