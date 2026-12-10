"""Root URL configuration."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path

from apps.demand.views import dashboard as demand_workspace

from apps.integrations.views import context_export
from apps.workflows.monitor_views import workflow_monitor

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
    path("workspace/workflow/<int:instance_id>/", workflow_monitor, name="workflow-monitor"),
    path("workspace/context/<str:kind>/<int:resource_id>/", context_export, name="context-export"),
    re_path(r"^(?P<document>.+\.md)$", markdown_document, name="markdown-document"),
]
