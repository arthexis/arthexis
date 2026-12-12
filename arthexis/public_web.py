"""Application-owned public web policy, opt-in for the HTTPS developer hub."""

from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse, HttpResponseNotFound
from django.shortcuts import render
from django.views.decorators.http import require_safe

from arthexis.markdown_site import markdown_home


def public_view(view):
    """Explicit opt-in for an anonymous-safe application endpoint."""
    view.arthexis_public = True
    return view


@public_view
@require_safe
def home(request):
    if settings.PUBLIC_WEB:
        return render(request, "base/public_home.html")
    return markdown_home(request)


@public_view
@require_safe
def readiness(request):
    # The proxy refuses to route if a release lacks the explicit web profile.
    if not settings.PUBLIC_WEB:
        return HttpResponseNotFound()
    return HttpResponse(status=204)


class PublicWebBoundary:
    """Deny internal protocol/docs routes and default to owner-only access."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        if not settings.PUBLIC_WEB:
            return None
        route = request.resolver_match
        if request.path_info.startswith("/ocpp/") or route.url_name == "markdown-document":
            return HttpResponseNotFound()
        if route.namespace == "admin" and route.url_name == "login" and request.method == "POST":
            from arthexis.password_recovery import within_budget
            from arthexis.request_logging import client_ip
            if not within_budget(client_ip(request), scope="login", limit=10, total=120):
                return HttpResponse("Please try again later.", status=429)
        if route.namespace == "admin" or getattr(view, "arthexis_public", False):
            return None
        if not admin.site.has_permission(request):
            return HttpResponseNotFound()
        return None
