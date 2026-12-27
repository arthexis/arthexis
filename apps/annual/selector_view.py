"""Opt-in campaign owner workspace. No choices in GET, redirects or sessions."""

from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.governance.models import OwnerState

from .editor import scope
from .selector import CARDS, live_records, lookup, normalize


@sensitive_post_parameters()
@never_cache
@require_http_methods(["GET", "POST"])
@csrf_protect
def selector(request, pk):
    user = request.user
    registry = getattr(settings, "ANNUAL_VISIBLE_INDEX", None)
    if not (
        registry and user.is_authenticated and user.is_active and user.is_superuser
    ):
        raise Http404
    state = get_object_or_404(OwnerState, owner=user)
    campaign = get_object_or_404(scope(state), pk=pk)
    if request.GET:
        raise Http404
    context = {"campaign": campaign, "cards": CARDS}
    if request.method == "POST":
        try:
            if (
                request.FILES
                or set(request.POST) - {"card", "csrfmiddlewaretoken"}
                or len(request.POST.getlist("csrfmiddlewaretoken")) > 1
            ):
                raise ValueError
            cards = normalize(request.POST.getlist("card"))
            docs = live_records()
            context["result"] = lookup(cards, registry, docs)
            context["incomplete"] = len(docs) != 523
        except ValueError:
            context["invalid"] = True
    response = render(
        request,
        "base/annual/selector.html",
        context,
        status=400 if context.get("invalid") else 200,
    )
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
