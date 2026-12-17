"""Independent owner session for a local GWay association replacement."""

from django import forms
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods

from arthexis.admin_site import render_operation
from .models import ExternalAccount, GovernanceEvent
from .services import GovernanceConflict, authorize, migrate_gway_operator_association


class RotationForm(forms.Form):
    account_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    expected_epoch = forms.IntegerField(min_value=1, max_value=2**63 - 1)
    expected_version = forms.IntegerField(min_value=1, max_value=2**31 - 1)
    replacement_subject = forms.RegexField(r"\A[0-9a-f]{24}\Z", max_length=24)
    confirmed = forms.BooleanField()


@require_http_methods(["GET", "POST"])
def rotate(request):
    authority = authorize(actor=request.user, operation="account.gway_operator_migration", resource="gway-remote")
    error = ""
    status = 200
    if request.method == "POST":
        form = RotationForm(request.POST)
        if not form.is_valid():
            error = "Invalid one-time migration request. Verify the public root ID and explicitly confirm."
            status = 400
        else:
            try:
                arguments = dict(form.cleaned_data)
                arguments.pop("confirmed")
                migrate_gway_operator_association(actor=request.user, **arguments)
                return redirect("admin:gway-account-rotation")
            except (GovernanceConflict, ValueError):
                error = "Association changed or replacement unavailable. Refresh and verify."
                status = 409
            except PermissionDenied:
                raise
    accounts = list(ExternalAccount.objects.filter(
        owner_epoch=authority.owner_epoch, provider="gway-remote",
        revoked_at__isnull=True,
    ).order_by("pk")[:51])
    return render_operation(request, "admin/gway_account_rotation.html", {
        "title": "GWay operator identity", "accounts": accounts[:50],
        "migration_completed": GovernanceEvent.objects.filter(operation="account.gway_operator_migration").exists(),
        "truncated": len(accounts) > 50, "epoch": authority.owner_epoch,
        "error": error,
    }, status=status)
