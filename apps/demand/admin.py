"""Service-backed product control plane, no generic catalog mutations."""

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max
from django.shortcuts import render
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from apps.configuration.codec import ConfigurationError, canonical_json, loads
from apps.governance.services import GovernanceConflict, authorize
from apps.integrations.operations import catalog_json

from . import release_trains, dependency_graph, portfolio, portfolio_scope, product_approval, product_operations
from .github_work import WorkRefreshPending
from .models import DependencySnapshot, FeedbackCohort, PortfolioCensusPage, PortfolioPolicy, PortfolioSnapshot, Product, StrategicItem, ReleaseTrain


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
                except WorkRefreshPending:
                    form.add_error("arguments", "Scoped GitHub refresh requested. Retry the same command after the collector runs.")
                    status = 409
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
            "form": form, "result": result, "catalog": catalog_json(product_operations.catalog(self.catalog_operations)),
        }, status=status)
        return response


@admin.register(StrategicItem)
class StrategicItemAdmin(ProductAdmin):
    """Read-only identity list plus approved strategic domain operations."""

    list_display = ("key", "kind", "parent", "created_at", "drive_link")
    list_filter = ("kind",)
    change_list_template = "admin/demand/strategicitem/change_list.html"
    catalog_operations = product_operations.STRATEGIC_OPERATIONS
    operation_url_name = "demand_strategicitem_operations"
    changelist_url_name = "admin:demand_strategicitem_changelist"
    catalog_title = "Strategic operations"
    catalog_label = "Strategic items"
    initial_operation = "arthexis_strategy_list"

    @admin.display(description="Drive")
    def drive_link(self, item):
        if item.kind == "story":
            return format_html('<a href="{}">Drive in Chat</a>',
                               reverse("admin:demand-drive-story", args=[item.pk]))
        return "—"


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


    def get_urls(self):
        return [path("map/", self.admin_site.operational_view(require_http_methods(["GET"])(self.investment_map)),
                     name="demand_portfoliosnapshot_map")] + super().get_urls()

    def investment_map(self, request):
        _owner(request)

        class MapForm(forms.Form):
            snapshot_id = forms.IntegerField(min_value=1)
            item_id = forms.IntegerField(min_value=1, required=False)
            history_offset = forms.IntegerField(min_value=0, required=False)
            scope_offset = forms.IntegerField(min_value=0, required=False)
            compare_before_id = forms.IntegerField(min_value=1, required=False)
            compare_section = forms.ChoiceField(choices=[("investments", "Investments"), ("repositories", "Repositories")], required=False)
            compare_offset = forms.IntegerField(min_value=0, required=False)
            offset = forms.IntegerField(min_value=0, required=False)

        latest = PortfolioSnapshot.objects.order_by("-number").values_list("pk", flat=True).first()
        form = MapForm(request.GET or None, initial={"snapshot_id": latest})
        result, history, points = None, None, []
        trail_points, trail_edges = [], []
        scope, comparison = None, None
        axes = None
        regions = None
        status = 200
        if request.GET and form.is_valid():
            data = form.cleaned_data
            try:
                result = portfolio.inspect(actor=request.user, snapshot_id=data["snapshot_id"],
                                           section="investments", offset=data["offset"] or 0)
                policy = result["policy_id"]
                from .models import PortfolioPolicy
                axes = PortfolioPolicy.objects.get(pk=policy).document
                region_policy = axes.get("regions", {"x_split": 50, "y_split": 50,
                    "labels": ["Low X / low Y", "High X / low Y", "Low X / high Y", "High X / high Y"]})
                regions = {**region_policy, "cx": 50+region_policy["x_split"]*5,
                           "cy": 340-region_policy["y_split"]*3}
                for item in result["items"]:
                    item["region"] = portfolio.map_region(item, axes)
                for item in result["items"]:
                    if item["x"] is not None and item["y"] is not None:
                        style = portfolio.visual_style(item, axes)
                        cx, cy = 50+item["x"]*5, 340-item["y"]*3
                        points.append({**item, **style, "cx": cx, "cy": cy,
                                       "left": cx-style["radius"], "top": cy-style["radius"],
                                       "diameter": 2*style["radius"]})
                if data["compare_before_id"]:
                    comparison = portfolio_scope.compare(actor=request.user, before_id=data["compare_before_id"],
                        after_id=data["snapshot_id"], section=data["compare_section"] or "investments",
                        offset=data["compare_offset"] or 0)
                if data["item_id"]:
                    scope = portfolio_scope.drilldown(actor=request.user, snapshot_id=data["snapshot_id"],
                        item_id=data["item_id"], offset=data["scope_offset"] or 0)
                    history = portfolio.trajectory(actor=request.user, item_id=data["item_id"],
                                                   offset=data["history_offset"] or 0)
                    previous = None
                    for point in history["items"]:
                        if (point["x"] is None or point["y"] is None
                                or point["x_axis"] != axes["x_axis"] or point["y_axis"] != axes["y_axis"]):
                            previous = None
                            continue
                        current = {**point, "cx": 50+point["x"]*5, "cy": 340-point["y"]*3}
                        if previous and not point["policy_changed"] and point["policy_id"] == previous["policy_id"]:
                            trail_edges.append({"x1": previous["cx"], "y1": previous["cy"],
                                                "x2": current["cx"], "y2": current["cy"]})
                        trail_points.append(current)
                        previous = current
            except ConfigurationError:
                form.add_error(None, "Unknown snapshot or policy.")
                status = 400
            except GovernanceConflict:
                form.add_error(None, "Portfolio integrity conflict.")
                status = 409
        elif request.GET:
            status = 400
        request.current_app = self.admin_site.name
        return render(request, "admin/demand/portfoliosnapshot/map.html", {
            **self.admin_site.each_context(request), "title": "Historical investment map",
            "form": form, "result": result, "points": points, "history": history,
            "axes": axes if result else None, "trail_points": trail_points, "trail_edges": trail_edges,
            "scope": scope, "comparison": comparison, "regions": regions,
        }, status=status)


@admin.register(PortfolioCensusPage)
class PortfolioCensusPageAdmin(ProductAdmin):
    list_display = ("census_id", "number", "expected_total", "final", "created_at")
    search_fields = ("digest",)
    change_list_template = "admin/demand/portfoliocensuspage/change_list.html"
    catalog_operations = product_operations.CENSUS_OPERATIONS
    operation_url_name = "demand_portfoliocensuspage_operations"
    changelist_url_name = "admin:demand_portfoliocensuspage_changelist"
    catalog_title = "Portfolio fixture census"
    catalog_label = "Census pages"
    initial_operation = "arthexis_portfolio_census_inspect"


@admin.register(PortfolioPolicy)
class PortfolioPolicyAdmin(ProductAdmin):
    list_display = ("number", "digest", "created_at")
    search_fields = ("digest",)
    change_list_template = "admin/demand/portfoliopolicy/change_list.html"
    catalog_operations = product_operations.SCOPE_OPERATIONS
    operation_url_name = "demand_portfoliopolicy_operations"
    changelist_url_name = "admin:demand_portfoliopolicy_changelist"
    catalog_title = "Portfolio scope analysis"
    catalog_label = "Portfolio policies"
    initial_operation = "arthexis_portfolio_scope_drilldown"


@admin.register(FeedbackCohort)
class FeedbackCohortAdmin(ProductAdmin):
    list_display = ("product", "release", "component", "kind", "code", "occurrences", "last_received")
    list_filter = ("kind", "code", "product")
    search_fields = ("fingerprint",)
    change_list_template = "admin/demand/feedbackcohort/change_list.html"
    catalog_operations = product_operations.FEEDBACK_OPERATIONS
    operation_url_name = "demand_feedbackcohort_operations"
    changelist_url_name = "admin:demand_feedbackcohort_changelist"
    catalog_title = "Product feedback history"
    catalog_label = "Feedback cohorts"
    initial_operation = "arthexis_feedback_inbox"


    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            receipt_count=Count("receipts"), latest_receipt=Max("receipts__received_at"))

    @admin.display(description="Reports", ordering="receipt_count")
    def occurrences(self, obj):
        return obj.receipt_count

    @admin.display(description="Last received", ordering="latest_receipt")
    def last_received(self, obj):
        return obj.latest_receipt


class ReleaseTrainForm(forms.Form):
    operation = forms.ChoiceField(choices=(("declare", "Freeze manifest"), ("inspect", "Reconcile evidence"), ("describe", "View frozen package")))
    command_id = forms.UUIDField(required=False)
    key = forms.CharField(max_length=80, required=False)
    document = forms.CharField(required=False, max_length=128 * 1024, widget=forms.Textarea(attrs={"rows": 14}))


@admin.register(ReleaseTrain)
class ReleaseTrainAdmin(admin.ModelAdmin):
    list_display = ("status_link", "digest", "owner_epoch", "created_at")
    list_display_links = None
    search_fields = ("key",)
    actions = None
    change_list_template = "admin/demand/releasetrain/change_list.html"
    readonly_fields = ("key", "command_id", "manifest", "digest", "actor", "owner_epoch", "created_at")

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

    @admin.display(description="Train", ordering="key")
    def status_link(self, obj):
        return format_html('<a href="{}">{}</a>',
                           reverse("admin:demand_releasetrain_status", args=(obj.pk,)), obj.key)

    def status(self, request, train_id):
        from django.http import HttpResponse
        from django.shortcuts import get_object_or_404
        from .release_train_status import snapshot

        _owner(request)
        train = get_object_or_404(self.get_queryset(request), pk=train_id)
        try:
            data = snapshot(request.user, train.key, request.GET.get("inspection"))
        except ConfigurationError:
            return HttpResponse("Release evidence unavailable or inconsistent.", status=409)
        request.current_app = self.admin_site.name
        return render(request, "admin/demand/releasetrain/status.html", {
            **self.admin_site.each_context(request), "title": f"Release train · {train.key}", **data,
        })

    def get_urls(self):
        return [
            path("<int:train_id>/status/", self.admin_site.operational_view(require_http_methods(["GET"])(self.status)),
                 name="demand_releasetrain_status"),
            path("operations/", self.admin_site.operational_view(require_http_methods(["GET", "POST"])(self.operations)),
                 name="demand_releasetrain_operations"),
        ] + super().get_urls()

    def operations(self, request):
        _owner(request)
        form = ReleaseTrainForm(request.POST if request.method == "POST" else None)
        result, status = None, 200
        if request.method == "POST":
            if form.is_valid():
                data = form.cleaned_data
                try:
                    if data["operation"] == "declare":
                        train = release_trains.declare(actor=request.user, command_id=data["command_id"],
                                                       document=loads(data["document"]))
                        key = train.key
                    else:
                        key = data["key"]
                        if data["operation"] == "inspect":
                            release_trains.inspect(actor=request.user, key=key, checks=loads(data["document"]))
                    result = canonical_json(release_trains.describe(actor=request.user, key=key))
                except ConfigurationError:
                    form.add_error("document", "Invalid or unavailable release evidence.")
                    status = 400
                except GovernanceConflict:
                    form.add_error("document", "Conflicting manifest or owner epoch.")
                    status = 409
            else:
                status = 400
        request.current_app = self.admin_site.name
        return render(request, "admin/demand/releasetrain/operations.html", {
            **self.admin_site.each_context(request), "title": "ReleaseTrain operations",
            "form": form, "result": result,
        }, status=status)
