"""Generic slash matching must preserve route precedence and authorization."""
from django.http import JsonResponse
from django.test import Client, override_settings
from django.urls import path
from django.views.decorators.http import require_http_methods

import pytest

from arthexis.url_normalization import normalized_path


@require_http_methods(["GET", "POST", "PATCH"])
def fixture_view(request):
    return JsonResponse({"method": request.method, "body": request.body.decode(),
                         "query": request.META["QUERY_STRING"], "path": request.path_info})


def distinct_view(request):
    return JsonResponse({"distinct": True})


urlpatterns = [
    path("with-slash/", fixture_view),
    path("without-slash", fixture_view),
    path("explicit", distinct_view),
    path("explicit/", fixture_view),
    path("_internal/", fixture_view),
    path("static/example/", fixture_view),
]


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__, PUBLIC_WEB=False)
def test_both_variants_preserve_method_body_and_query():
    c = Client()
    for url, canonical in (("/with-slash", "/with-slash/"),
                           ("/without-slash/", "/without-slash")):
        r = c.patch(url + "?a=1&a=2", data="fixture", content_type="text/plain")
        assert r.status_code == 200
        assert r.json() == {"method": "PATCH", "body": "fixture",
                            "query": "a=1&a=2", "path": canonical}


@override_settings(ROOT_URLCONF=__name__)
def test_exact_routes_and_excluded_namespaces():
    for value in ("/explicit", "/explicit/", "/missing", "/with-slash//",
                  "/_internal", "/static/example", "/"):
        assert normalized_path(value) == value


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_real_urlconf_preserves_public_and_protected_routes():
    c = Client()
    for suffix in ("", "/"):
        assert c.get("/health" + suffix).status_code == 200
        assert c.get("/ocpp/health" + suffix).status_code == 404
        assert c.get("/workbench/login" + suffix).status_code == 200
        assert c.get("/workbench" + suffix).status_code == 302
        assert c.get("/admin" + suffix).status_code == 404
    assert normalized_path("/_public-web-ready") == "/_public-web-ready"
