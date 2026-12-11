"""Owner control-plane inventory; no provider discovery or remote execution."""

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.demand import product_operations
from apps.demand.admin import ProductAdmin
from apps.governance.services import GovernanceConflict, local_operation
from apps.integrations import operations
from arthexis.admin_site import render_operation

# Inventory of not-yet-adapted domains, not a callable registry or authority.
GAPS = (
    ("Configuration", "Definition review, publication and governed record operations"),
    ("Governance", "Delegations, revocation and external-account association"),
    ("Packages", "Change package review, exact evidence and acceptance"),
    ("Deployments", "Plan preview, freeze, approval, observations and uncertain receipts"),
    ("Recovery", "Redacted diagnostics and publication; destructive recovery stays offline"),
    ("Fleet and incidents", "Reviewed evidence and authority-bound operations; GWay remains execution authority"),
    ("External presentation", "Versioned published projections and scoped intake are not activated"),
)

READ_ADAPTER = "admin:capability-inventory"


def _groups():
    """Use registered manual catalogs, including future separately merged catalogs."""
    groups = []
    for model, model_admin in sorted(admin.site._registry.items(), key=lambda item: item[0]._meta.label_lower):
        if isinstance(model_admin, ProductAdmin):
            groups.append((model._meta.label_lower, model_admin.catalog_title, model_admin))
    return groups


class ReadForm(forms.Form):
    operation = forms.ChoiceField()
    arguments = forms.CharField(max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 8}))

    def __init__(self, *args, contracts, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["operation"].choices = [(op["id"], op["id"]) for op in contracts]


@require_http_methods(["GET", "POST"])
def inventory(request):
    """Read selected bounded contracts, with the same local audit as the MCP adapter."""
    if not request.user.is_staff:
        raise PermissionDenied("Owner administration required.")
    try:
        with local_operation(actor=request.user, operation="admin.capability.inspect", resource="admin"):
            groups = _groups()
            names = {key: title for key, title, _ in groups}
            selected = request.GET.get("group", "core")
            base = operations.operation_catalog()
            if selected == "core":
                manifest = base
            elif selected in names:
                model_admin = next(item[2] for item in groups if item[0] == selected)
                manifest = product_operations.catalog(model_admin.catalog_operations)
            else:
                raise ConfigurationError("Unknown capability group.")
            reads = [op for op in base["operations"] if op["manual_path"] == READ_ADAPTER]
            form = ReadForm(request.POST if request.method == "POST" else None,
                            contracts=reads, initial={"arguments": "{}"})
            result = None
            status = 200
            if request.method == "POST":
                if selected != "core" or not form.is_valid():
                    status = 400
                else:
                    try:
                        # Only the explicit read adapter's operation IDs are accepted.
                        # Domain handlers retain their own admission and validation.
                        data = operations.call(request.user, form.cleaned_data["operation"],
                                               loads(form.cleaned_data["arguments"]))
                        result = canonical_json(data)
                    except ConfigurationError:
                        form.add_error("arguments", "Invalid or unavailable read operation.")
                        status = 400
                    except GovernanceConflict:
                        form.add_error("arguments", "Concurrent change; refresh.")
                        status = 409
            return render_operation(request, "admin/capability_inventory.html", {
                "title": "Capability inventory", "selected": selected,
                "groups": [(key, title, reverse("admin:" + item.operation_url_name))
                           for key, title, item in groups],
                "manifest": canonical_json(manifest), "contracts": manifest["operations"],
                "form": form, "result": result, "gaps": GAPS,
            }, status=status)
    except ConfigurationError:
        from django.http import HttpResponseBadRequest
        return HttpResponseBadRequest("Invalid capability group.")
    except GovernanceConflict:
        from django.http import HttpResponse
        return HttpResponse("Concurrent authority change; refresh.", status=409)
