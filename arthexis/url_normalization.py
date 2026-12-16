"""Resolve optional terminal slashes before Django dispatch.

Exact registered routes always take precedence. A catch-all is not an
explicit route. The normal authorization and middleware chain still runs.
"""
from django.urls import Resolver404, resolve


def explicit_match(path, urlconf=None):
    try:
        match = resolve(path, urlconf=urlconf)
    except Resolver404:
        return None
    if match.namespace == "admin" and getattr(match.func, "__name__", "") == "catch_all_view":
        return None
    return match


def normalized_path(path, urlconf=None):
    if not path.startswith("/") or path == "/" or path.endswith("//"):
        return path
    # Private infrastructure endpoints and static resources retain exact
    # matching, since the reverse proxy owns those namespaces.
    if path.startswith(("/_", "/static/", "/media/")) or path in ("/static", "/media"):
        return path
    if explicit_match(path, urlconf) is not None:
        return path
    alternative = path[:-1] if path.endswith("/") else path + "/"
    if explicit_match(alternative, urlconf) is not None:
        return alternative
    return path


class OptionalTrailingSlashMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        old = request.path_info
        new = normalized_path(old, getattr(request, "urlconf", None))
        if new != old:
            # Preserve script prefix, query string, HTTP method and body.
            request.path_info = new
            request.path = request.path[:-len(old)] + new
            request.META["PATH_INFO"] = new
        return self.get_response(request)
