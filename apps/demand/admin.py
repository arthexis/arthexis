"""Service-backed product control plane, no generic catalog mutations."""

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize

from . import dependency_graph, product_approval, product_operations
from .models import DependencySnapshot, PortfolioSnapshot, Product, StrategicItem


class OperationForm(forms.Form):
    operation = forms.ChoiceField()

    def __init__(self, *args, operations, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["operation"].choices = [(op.name, op.name) for op in operations]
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
    catalog_operations = product_operations.OPERATIONS
    operation_url_name = "demand_product_operations"
    changelist_url_name = "admin:demand_product_changelist"
    catalog_title = "Product operations"
    catalog_label = "Products"
    initial_operation = "arthexis_product_list"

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
                 name=self.operation_url_name),
        ] + super().get_urls()

    def operations(self, request):
        _owner(request)
        form = OperationForm(request.POST if request.method == "POST" else None,
                             operations=self.catalog_operations,
                             initial={"operation": self.initial_operation, "arguments": '{"after_id":0,"limit":50}'})
        result = None
        status = 200
        if request.method == "POST":
            if form.is_valid():
                data = form.cleaned_data
                op = next(op for op in self.catalog_operations if op.name == data["operation"])
                try:
                    arguments = loads(data["arguments"])
                    if op.write and not data["confirm"]:
                        preview = product_approval.preview(actor=request.user, operation=op.name, arguments=arguments)
                        result = canonical_json(preview)
                        form = OperationForm(operations=self.catalog_operations, initial={**data, "approval_digest": preview["approval_digest"]})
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
            **self.admin_site.each_context(request), "title": self.catalog_title, "catalog_label": self.catalog_label,
            "changelist_url_name": self.changelist_url_name,
            "form": form, "result": result, "catalog": canonical_json(product_operations.catalog(self.catalog_operations)),
        }, status=status)
        return response


@admin.register(StrategicItem)
class StrategicItemAdmin(ProductAdmin):
    """Read-only identity list plus approved strategic domain operations."""

    list_display = ("key", "kind", "parent", "created_at")
    list_filter = ("kind",)
    change_list_template = "admin/demand/strategicitem/change_list.html"
    catalog_operations = product_operations.STRATEGIC_OPERATIONS
    operation_url_name = "demand_strategicitem_operations"
    changelist_url_name = "admin:demand_strategicitem_changelist"
    catalog_title = "Strategic operations"
    catalog_label = "Strategic items"
    initial_operation = "arthexis_strategy_list"


@admin.register(DependencySnapshot)
class DependencySnapshotAdmin(ProductAdmin):
    list_display = ("number", "node_count", "edge_count", "created_at")
    search_fields = ("digest",)
    change_list_template = "admin/demand/dependencysnapshot/change_list.html"
    catalog_operations = product_operations.DEPENDENCY_OPERATIONS
    operation_url_name = "demand_dependencysnapshot_operations"
    changelist_url_name = "admin:demand_dependencysnapshot_changelist"
    catalog_title = "Dependency graph operations"
    catalog_label = "Dependency snapshots"
    initial_operation = "arthexis_dependency_list"


    def get_urls(self):
        return [
            path("explore/", self.admin_site.operational_view(require_http_methods(["GET"])(self.explore)),
                 name="demand_dependencysnapshot_explore"),
        ] + super().get_urls()

    def explore(self, request):
        _owner(request)
        class ExplorerForm(forms.Form):
            snapshot_id = forms.IntegerField(min_value=1)
            root = forms.CharField(max_length=100, required=False)
            direction = forms.ChoiceField(choices=[("downstream", "Affected consumers"), ("upstream", "Dependencies")])
            offset = forms.IntegerField(min_value=0, required=False)

        latest = DependencySnapshot.objects.order_by("-number").values_list("pk", flat=True).first()
        form = ExplorerForm(request.GET or None, initial={"snapshot_id": latest, "direction": "downstream", "offset": 0})
        result = None
        status = 200
        if request.GET:
            if form.is_valid():
                data = form.cleaned_data
                try:
                    if data["root"]:
                        result = dependency_graph.confidence_impact(
                            actor=request.user, snapshot_id=data["snapshot_id"], root=data["root"],
                            direction=data["direction"], offset=data["offset"] or 0, limit=30)
                    else:
                        result = dependency_graph.inspect(actor=request.user, snapshot_id=data["snapshot_id"],
                                                         section="nodes", offset=data["offset"] or 0, limit=30)
                except ConfigurationError:
                    form.add_error(None, "Invalid snapshot or node.")
                    status = 400
                except GovernanceConflict:
                    form.add_error(None, "Snapshot integrity conflict.")
                    status = 409
            else:
                status = 400
        request.current_app = self.admin_site.name
        return render(request, "admin/demand/dependencysnapshot/explore.html", {
            **self.admin_site.each_context(request), "title": "Dependency graph explorer",
            "form": form, "result": result,
            "previous_offset": max(0, (form.cleaned_data.get("offset") or 0)-30) if result else 0,
        }, status=status)


@admin.register(PortfolioSnapshot)
class PortfolioSnapshotAdmin(ProductAdmin):
    list_display = ("number", "repository_count", "investment_count", "created_at")
    search_fields = ("digest",)
    change_list_template = "admin/demand/portfoliosnapshot/change_list.html"
    catalog_operations = product_operations.PORTFOLIO_OPERATIONS
    operation_url_name = "demand_portfoliosnapshot_operations"
    changelist_url_name = "admin:demand_portfoliosnapshot_changelist"
    catalog_title = "Strategic portfolio operations"
    catalog_label = "Portfolio snapshots"
    initial_operation = "arthexis_portfolio_list"
