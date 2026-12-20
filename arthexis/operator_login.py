"""Explicit browser pairing; no password, reset token or browser storage export."""
import secrets

from django.conf import settings
from django.contrib.auth import login, logout
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden, HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from apps.governance import operator_sessions as operators
from arthexis.password_recovery import within_budget
from arthexis.public_web import public_view
from arthexis.request_logging import client_ip

PAIR_KEY = "operator_pair_key"
PAIR_NONCE = "operator_pair_nonce"
SESSION_KEY = "operator_session_key"
# Permit only reviewed inspection surfaces, including explicit logout.
BROWSER_ROUTES = frozenset({"admin:workbench-products", "admin:demand-drive-inspect"})


@public_view
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def pair(request):
    if not settings.PUBLIC_WEB or settings.SESSION_ENGINE != "django.contrib.sessions.backends.db":
        return HttpResponseNotFound()
    if request.user.is_authenticated:
        return HttpResponseForbidden("Sign out before pairing another identity.")
    context = {"challenge_id": request.session.get(PAIR_KEY)}
    if request.method == "POST":
        action = request.POST.get("action")
        if not within_budget(client_ip(request), scope="operator-pair", limit=12, total=120):
            return render(request, "admin/operator_login.html", {"error": "Try again later."}, status=429)
        try:
            if action == "begin":
                nonce = secrets.token_urlsafe(32)
                pairing = operators.begin(nonce=nonce)
                request.session.cycle_key()
                request.session[PAIR_KEY] = str(pairing.key)
                request.session[PAIR_NONCE] = nonce
                context["challenge_id"] = str(pairing.key)
            elif action == "finish":
                key = request.session.get(PAIR_KEY)
                nonce = request.session.get(PAIR_NONCE)
                if not key or not nonce:
                    raise PermissionDenied
                pairing = operators.consume(challenge_id=key, nonce=nonce)
                login(request, pairing.binding.user, backend="django.contrib.auth.backends.ModelBackend")
                request.session.pop(PAIR_KEY, None)
                request.session[SESSION_KEY] = str(pairing.key)
                request.session[PAIR_NONCE] = nonce
                request.session.set_expiry(int(operators.SESSION_TTL.total_seconds()))
                return redirect("admin:workbench-products")
            else:
                raise PermissionDenied
        except PermissionDenied:
            context["error"] = "Pairing unavailable, not approved, or expired. Start a new request if needed."
            return render(request, "admin/operator_login.html", context, status=403)
    return render(request, "admin/operator_login.html", context)


class OperatorSessionMiddleware:
    """Reject stale, manually authenticated or out-of-policy operator sessions."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            return self.get_response(request)
        if request.user.username != operators.USERNAME:
            # A changed username cannot turn a paired session into a normal login.
            if request.session.get(SESSION_KEY):
                logout(request)
                return HttpResponseForbidden("Operator session unavailable.")
            return self.get_response(request)
        binding = operators.session_binding(
            user=request.user, challenge_id=request.session.get(SESSION_KEY),
            nonce=request.session.get(PAIR_NONCE))
        if binding is None:
            logout(request)
            return HttpResponseForbidden("Operator session unavailable.")
        request.operator_binding = binding
        with operators.operator_context(binding, "browser"):
            # Template rendering is part of get_response, preserving attribution.
            return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        if not hasattr(request, "operator_binding"):
            return None
        route = request.resolver_match.view_name
        if route == "admin:logout" and request.method == "POST":
            return None
        if route not in BROWSER_ROUTES or request.method not in ("GET", "HEAD"):
            return HttpResponseForbidden("This operator browser route is not admitted.")
        return None
