"""Unified owner control plane; never a substitute for domain admission."""

from functools import wraps

from django.contrib.admin import AdminSite
from django.conf import settings
from django.shortcuts import redirect
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import path

from apps.governance.services import authorize


class ArthexisAdminSite(AdminSite):
    site_header = "Arthexis Administration"
    site_title = "Arthexis"
    index_title = "Control plane"
    index_template = "admin/arthexis_index.html"
    login_template = "admin/workbench_login.html"

    def password_change(self, request, extra_context=None):
        if settings.PUBLIC_WEB:
            return redirect("password_reset")
        return super().password_change(request, extra_context)

    def has_permission(self, request):
        if not super().has_permission(request):
            return False
        try:
            authorize(actor=request.user, operation="admin.access", resource="admin")
        except PermissionDenied:
            return False
        return True

    def operational_view(self, view):
        """Redirect anonymous requests through Admin; deny unauthorized identities."""
        guarded = self.admin_view(view)

        @wraps(view)
        def wrapped(request, *args, **kwargs):
            # Admin's own guard redirects anonymous visitors to login with next.
            # Authenticated but unauthorized users must still fail closed.
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied("Owner administration required.")
            return guarded(request, *args, **kwargs)

        return wrapped

    def get_urls(self):
        from arthexis.admin_capabilities import inventory
        from arthexis.mail_views import providers
        from apps.demand.views import dashboard
        from apps.demand import drive_views, pull_drive_views
        from apps.integrations.views import context_export
        from apps.workflows import designer_views, monitor_views

        from arthexis.workbench_inbox import view as workbench_inbox

        from arthexis.workbench_packages import catalog_view, detail_view

        from arthexis.workbench_workflows import view as workflow_index

        from arthexis.workbench_infrastructure import view as infrastructure_view, detail_view as deployment_detail_view

        from arthexis.workbench_search import view as search_view

        from arthexis.workbench_inventory import view as inventory_view

        from apps.demand.repository_activity import view as product_catalog
        from apps.demand.product_architecture import view as product_architecture

        from arthexis.workbench_retirement import view as retirement_view
        from apps.governance.rotation_views import rotate
        from apps.annual import bitacora_views

        operations = [
            ("bitacoras/", bitacora_views.index, "bitacora-index"),
            ("bitacoras/add/", bitacora_views.edit_log, "bitacora-add"),
            ("bitacoras/<slug:log_slug>/edit/", bitacora_views.edit_log, "bitacora-edit"),
            ("bitacoras/<slug:log_slug>/entries/add/", bitacora_views.edit_entry, "bitacora-entry-add"),
            ("bitacoras/<slug:log_slug>/entries/<slug:entry_slug>/edit/", bitacora_views.edit_entry, "bitacora-entry-edit"),
            ("products/", product_catalog, "workbench-products"),
            ("products/repositories/<int:repository_id>/retirement/", retirement_view, "workbench-retirement"),
            ("products/<slug:key>/architecture/", product_architecture, "workbench-product-architecture"),
            ("inventory/", inventory_view, "workbench-inventory"),
            ("governance/gway-accounts/", rotate, "gway-account-rotation"),
            ("search/", search_view, "workbench-search"),
            ("infrastructure/", infrastructure_view, "workbench-infrastructure"),
            ("infrastructure/plans/<int:plan_id>/", deployment_detail_view, "workbench-deployment-detail"),
            ("workflows/", workflow_index, "workbench-workflows"),
            ("packages/", catalog_view, "workbench-packages"),
            ("packages/<int:package_id>/", detail_view, "workbench-package-detail"),
            ("inbox/", workbench_inbox, "workbench-inbox"),
            ("capabilities/", inventory, "capability-inventory"),
            ("mail/", providers, "mail-providers"),
            ("workspace/", dashboard, "demand-workspace"),
            ("workspace/story/<int:item_id>/drive/", drive_views.story, "demand-drive-story"),
            ("workspace/drive/<uuid:drive_id>/", drive_views.inspect, "demand-drive-inspect"),
            ("workspace/drive/operations/", drive_views.operations, "demand-drive-operations"),
            ("workspace/issue/", drive_views.issue_review, "demand-drive-issue"),
            ("workspace/pull/<int:pull_id>/", pull_drive_views.review, "demand-drive-pull"),
            ("workspace/drives/", drive_views.ongoing, "demand-drive-list"),
            ("workspace/designer/", designer_views.index, "workflow-designer-index"),
            ("workspace/designer/<int:definition_id>/", designer_views.edit, "workflow-designer"),
            ("workspace/workflow/<int:instance_id>/", monitor_views.workflow_monitor, "workflow-monitor"),
            ("workspace/workflow/<int:instance_id>/command/", monitor_views.workflow_command, "workflow-command"),
            ("workspace/workflow/<int:instance_id>/observation/", monitor_views.external_observation, "workflow-observation"),
            ("workspace/workflow/<int:instance_id>/recovery/", monitor_views.failure_recovery, "workflow-recovery"),
            ("workspace/context/<str:kind>/<int:resource_id>/", context_export, "context-export"),
        ]
        return [path(route, self.operational_view(view), name=name)
                for route, view, name in operations] + super().get_urls()


def render_operation(request, template, context, *, status=200):
    """Render all specialized owner views in the same Admin shell."""
    from django.contrib import admin

    request.current_app = admin.site.name
    return render(request, template, {**admin.site.each_context(request), **context}, status=status)
