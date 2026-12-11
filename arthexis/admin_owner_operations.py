"""Owner-only local operation form; no generic model mutations or remote execution."""

from django import forms
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict
from apps.integrations import owner_approval, owner_operations
from arthexis.admin_site import render_operation


class OwnerForm(forms.Form):
    operation = forms.ChoiceField(choices=[(op.name, op.name) for op in owner_operations.OPERATIONS])
    arguments = forms.CharField(max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 10}))
    confirm = forms.BooleanField(required=False, label="Confirm exact local operation")
    approval_digest = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput)
    approve_only = forms.BooleanField(required=False, label="Confirm for later fixture execution only")


@require_http_methods(["GET", "POST"])
def operations(request):
    form = OwnerForm(request.POST if request.method == "POST" else None,
                     initial={"operation": "arthexis_recovery_diagnostics", "arguments": "{}"})
    result = None
    status = 200
    if request.method == "POST":
        if not form.is_valid():
            status = 400
        else:
            data = form.cleaned_data
            name = data["operation"]
            try:
                arguments = loads(data["arguments"])
                op = owner_operations.validate(name, arguments)
                if op.write and not data["confirm"]:
                    preview = owner_approval.preview(actor=request.user, operation=name, arguments=arguments)
                    result = canonical_json(preview)
                    form = OwnerForm(initial={**data, "approval_digest": preview["approval_digest"]})
                elif op.write:
                    approval_id = owner_approval.approve(actor=request.user, operation=name, arguments=arguments,
                                                         expected_digest=data["approval_digest"])
                    result = canonical_json({"approval_id": approval_id} if data["approve_only"] else
                        owner_approval.execute(actor=request.user, operation=name, arguments=arguments, approval_id=approval_id))
                elif data["confirm"] or data["approve_only"] or data["approval_digest"]:
                    raise ConfigurationError("Read operations do not use confirmation.")
                else:
                    result = canonical_json(owner_approval.execute(actor=request.user, operation=name, arguments=arguments))
            except GovernanceConflict:
                form.add_error("arguments", "Authority or revision changed; refresh.")
                status = 409
            except ConfigurationError:
                form.add_error("arguments", "Invalid or unavailable local operation.")
                status = 400
    return render_operation(request, "admin/owner_operations.html", {
        "title": "Governed local operations", "form": form, "result": result,
        "catalog": canonical_json({"operations": [op.contract() for op in owner_operations.OPERATIONS],
                                   "complete": False, "live_provider": False}),
    }, status=status)
