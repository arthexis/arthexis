"""Authenticated owner import surface; no network access or dispatch."""
from django import forms
from django.http import HttpResponseNotAllowed
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from apps.configuration.codec import ConfigurationError, loads
from apps.demand import inventory
from apps.governance.services import GovernanceConflict
from arthexis.admin_site import render_operation


class InventoryForm(forms.Form):
    document = forms.CharField(max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 12}))
    expected_digest = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput)


@never_cache
@csrf_protect
def view(request):
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(["GET", "POST"])
    form = InventoryForm(request.POST if request.method == "POST" else None)
    result = None
    status = 200
    if request.method == "POST":
        if form.is_valid():
            try:
                doc = loads(form.cleaned_data["document"])
                if request.POST.get("phase") == "preview":
                    result = inventory.preview(actor=request.user, document=doc)
                    form = InventoryForm(initial={"document": form.cleaned_data["document"],
                                                  "expected_digest": result["digest"]})
                elif request.POST.get("phase") == "commit":
                    result = inventory.commit(actor=request.user, document=doc,
                                              expected_digest=form.cleaned_data["expected_digest"])
                    form = InventoryForm()
                else:
                    raise ConfigurationError("Invalid import phase.")
            except (ConfigurationError, GovernanceConflict):
                form.add_error("document", "Invalid or conflicting inventory; review and retry.")
                status = 409
        else:
            status = 400
    return render_operation(request, "admin/workbench_inventory.html", {
        "title": "Import development inventory", "form": form, "result": result,
    }, status=status)
