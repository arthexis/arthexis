"""Root URL configuration."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path

from apps.demand.views import dashboard as demand_workspace

from apps.integrations.views import context_export
from apps.workflows.monitor_views import workflow_command, workflow_monitor
from apps.workflows import designer_views

from arthexis.markdown_site import markdown_document, markdown_home


def health(request):
    """Return a dependency-light HTTP liveness response."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("", markdown_home, name="markdown-home"),
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    path("ocpp/", include("apps.ocpp.urls")),
    path("workspace/", demand_workspace, name="demand-workspace"),
    path("workspace/designer/", designer_views.index, name="workflow-designer-index"),
    path("workspace/designer/<int:definition_id>/", designer_views.edit, name="workflow-designer"),
    path("workspace/workflow/<int:instance_id>/", workflow_monitor, name="workflow-monitor"),
    path("workspace/workflow/<int:instance_id>/command/", workflow_command, name="workflow-command"),
    path("workspace/context/<str:kind>/<int:resource_id>/", context_export, name="context-export"),
    re_path(r"^(?P<document>.+\.md)$", markdown_document, name="markdown-document"),
]
