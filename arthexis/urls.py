"""Root URL configuration."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path

from arthexis.markdown_site import markdown_document
from arthexis.public_web import home, public_view, readiness
from arthexis import password_recovery


@public_view
def health(request):
    """Return a dependency-light HTTP liveness response."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("", home, name="markdown-home"),
    path("health/", health, name="health"),
    path("_public-web-ready/", readiness, name="public-web-ready"),
    *password_recovery.urlpatterns,
    path("workbench/", admin.site.urls),
    path("ocpp/", include("apps.ocpp.urls")),
    re_path(r"^(?P<document>.+\.md)$", markdown_document, name="markdown-document"),
]
