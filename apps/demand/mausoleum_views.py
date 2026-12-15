"""Owner Workbench adapter; no anonymous archive or workflow side effects."""
from django import forms
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize
from arthexis.admin_site import render_operation
from . import mausoleum


class EpitaphForm(forms.Form):
    expected = forms.IntegerField(min_value=0, label="Expected revision")
    document = forms.CharField(max_length=16000, widget=forms.Textarea(attrs={"rows": 16}))


@require_http_methods(["GET", "POST"])
def archive(request):
    authorize(actor=request.user, operation="mausoleum.read", resource="mausoleum")
    form = EpitaphForm(request.POST if request.method == "POST" and request.POST.get("action") == "publish" else None,
                       initial={"expected": 0, "document": "{}"})
    error = ""
    if request.method == "POST":
        try:
            if request.POST.get("action") == "seed":
                mausoleum.install_seeds(actor=request.user)
            elif request.POST.get("action") == "publish" and form.is_valid():
                mausoleum.publish(actor=request.user, expected=form.cleaned_data["expected"],
                                  document=loads(form.cleaned_data["document"]))
            else:
                raise ConfigurationError("Invalid curation command.")
            return redirect("admin:workbench-mausoleum")
        except (ConfigurationError, GovernanceConflict):
            error = "Invalid or changed epitaph. Review the current archive and retry."
    rows = mausoleum.archive(actor=request.user)
    if request.method == "GET" and request.GET.get("edit"):
        selected = next((r for r in rows if r.key == request.GET["edit"]), None)
        if selected:
            form = EpitaphForm(initial={"expected": selected.number, "document": canonical_json(selected.document)})
    return render_operation(request, "demand/mausoleum.html", {
        "title": "Mausoleum of Legacies", "entries": rows, "form": form, "error": error,
    }, status=409 if error else 200)


@require_http_methods(["POST"])
def refine(request, item_id):
    authorize(actor=request.user, operation="mausoleum.refine", resource=f"story-item:{item_id}")
    from .models import StrategicItem
    from django.http import Http404
    item = StrategicItem.objects.filter(pk=item_id, kind="story").first()
    story = item.revisions.order_by("-number").first() if item else None
    if story is None:
        raise Http404
    try:
        if int(request.POST.get("story_revision", "0")) != story.pk:
            raise GovernanceConflict("Story changed.")
        if request.POST.get("action") == "proposal":
            mausoleum.revise_proposal(actor=request.user, story_id=story.pk,
                expected=int(request.POST.get("expected", "-1")),
                labels=[label.strip() for label in request.POST.get("labels", "").splitlines() if label.strip()],
                context=request.POST.get("context", "").strip())
        elif request.POST.get("action") == "disposition":
            mausoleum.dispose(actor=request.user, story_id=story.pk,
                token=request.POST.get("token"), disposition=request.POST.get("disposition"),
                reason=request.POST.get("reason", "").strip())
        else:
            raise ConfigurationError("Invalid Refine action.")
    except (ConfigurationError, GovernanceConflict, ValueError):
        return render_operation(request, "demand/drive.html", {
            "title": "Refine", "story": story,
            "error": "Decision context changed or invalid. Refresh before retrying.",
        }, status=409)
    return redirect(reverse("admin:demand-drive-story", args=[item_id]))
