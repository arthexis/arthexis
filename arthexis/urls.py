"""Root URL configuration."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, re_path

from arthexis.annual import annual
from arthexis.markdown_site import markdown_document
from arthexis.public_web import home, public_view, readiness
from arthexis import intercal, operator_login, password_recovery
from apps.demand.github_webhook import receive


@public_view
def health(request):
    """Return a dependency-light HTTP liveness response."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("intercal", intercal.editor, name="intercal"),
    path("intercal/ui/<str:filename>", intercal.editor),
    path(f"intercal/{intercal.REVISION}/<path:member>", intercal.asset),
    path("1967", annual, name="annual-1967"),
    path("", home, name="markdown-home"),
    path("webhooks/github/work/", receive, name="github-work-webhook"),
    path("health/", health, name="health"),
    path("_public-web-ready/", readiness, name="public-web-ready"),
    *password_recovery.urlpatterns,
    path("workbench/operator-login/", operator_login.pair, name="operator-login"),
    path("workbench/", admin.site.urls),
    re_path(r"^(?P<document>.+\.md)$", markdown_document, name="markdown-document"),
]
