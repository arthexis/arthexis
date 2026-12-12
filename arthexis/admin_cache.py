"""Apply the control-plane cache fence even to redirects and denied requests."""

from django.utils.cache import add_never_cache_headers


class AdminNoStoreMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info == "/workbench" or request.path_info.startswith("/workbench/"):
            add_never_cache_headers(response)
        return response
