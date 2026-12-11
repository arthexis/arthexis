"""Service-backed product control plane, no generic catalog mutations."""

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize

from . import product_approval, product_operations
from .models import Product


class OperationForm(forms.Form):
    operation = forms.ChoiceField(choices=[(op.name, op.name) for op in product_operations.OPERATIONS])
    arguments = forms.CharField(max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 12}))
    confirm = forms.BooleanField(required=False)
    approval_digest = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput)
    approve_only = forms.BooleanField(required=False, label="Approve for later fixture execution only")


def _owner(request):
    if not request.user.is_staff:
        raise PermissionDenied("Owner administration required.")
    authorize(actor=request.user, operation="product.admin", resource="products")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("key", "created_at")
    search_fields = ("key",)
    actions = None
    change_list_template = "admin/demand/product/change_list.html"

    def has_module_permission(self, request):
        try:
            _owner(request)
        except PermissionDenied:
            return False
        return True

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_urls(self):
        return [
            path("operations/", self.admin_site.operational_view(require_http_methods(["GET", "POST"])(self.operations)),
                 name="demand_product_operations"),
        ] + super().get_urls()

    def operations(self, request):
        _owner(request)
        form = OperationForm(request.POST if request.method == "POST" else None,
                             initial={"operation": "arthexis_product_list", "arguments": '{"after_id":0,"limit":50}'})
        result = None
        status = 200
        if request.method == "POST":
            if form.is_valid():
                data = form.cleaned_data
                op = next(op for op in product_operations.OPERATIONS if op.name == data["operation"])
                try:
                    arguments = loads(data["arguments"])
                    if op.write and not data["confirm"]:
                        preview = product_approval.preview(actor=request.user, operation=op.name, arguments=arguments)
                        result = canonical_json(preview)
                        form = OperationForm(initial={**data, "approval_digest": preview["approval_digest"]})
                    elif op.write:
                        approval_id = product_approval.approve(
                            actor=request.user, operation=op.name, arguments=arguments,
                            expected_digest=data["approval_digest"],
                        )
                        result = canonical_json({"approval_id": approval_id} if data["approve_only"] else
                            product_approval.execute(actor=request.user, operation=op.name,
                                                     arguments=arguments, approval_id=approval_id))
                    else:
                        result = canonical_json(product_approval.execute(
                            actor=request.user, operation=op.name, arguments=arguments))
                except ConfigurationError:
                    form.add_error("arguments", "Invalid or unavailable catalog evidence.")
                    status = 400
                except GovernanceConflict:
                    form.add_error("arguments", "Conflicting catalog revision or receipt; refresh.")
                    status = 409
            else:
                status = 400
        request.current_app = self.admin_site.name
        response = render(request, "admin/demand/product/operations.html", {
            **self.admin_site.each_context(request), "title": "Product and strategic operations",
            "form": form, "result": result, "catalog": canonical_json(product_operations.catalog()),
        }, status=status)
        return response
