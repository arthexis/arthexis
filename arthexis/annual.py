"""Read-only historical edition, curated independently of operational data."""

import json
from functools import cache
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_safe

from apps.annual.chronicle import chronicle
from apps.annual.feed import edition
from apps.annual.press import birthdays
from apps.annual.products import placements
from apps.annual.supplements import supplements
from arthexis.public_web import public_view


@cache
def _weather():
    return json.loads(Path(__file__).with_name("weather1967.json").read_text(encoding="utf-8"))


def _calendar(request):
    days = chronicle()
    key = request.GET.get("fecha")
    return {
        "chronicle": days,
        "extras": supplements(),
        "births": birthdays(),
        "observations": _weather(),
        "placements": placements(),
        "fallback_date": "1967-" + key if key in days else "1967",
    }


@public_view
@require_safe
def annual(request):
    """Serve a single calendar so the browser can select the reader's local date."""
    return render(
        request, "base/annual/index.html", {"edition": edition(), **_calendar(request)}
    )


_FONT_DIR = Path(__file__).with_name("annual_fonts")
_FONTS = frozenset(
    {
        "alfa-slab-one-latin-400-normal",
        "oswald-latin-600-normal",
        "source-serif-4-latin-400-normal",
        "archivo-narrow-latin-600-normal",
    }
)


@public_view
@require_safe
@cache_control(public=True, max_age=86400)
def annual_font(request, font):
    """Serve only the bundled Latin faces independently of the admin static root."""
    if font not in _FONTS:
        raise Http404
    return HttpResponse(
        (_FONT_DIR / f"{font}.woff2").read_bytes(), content_type="font/woff2"
    )


@public_view
@require_safe
def annual_font_licenses(request):
    """Provide the original copyright and OFL notices for the four faces."""
    return HttpResponse(
        (_FONT_DIR / "OFL.txt").read_bytes(), content_type="text/plain; charset=utf-8"
    )


@require_safe
def desk(request, pk=None):
    """Only the current owner may render a private alternative edition."""
    from django.shortcuts import get_object_or_404
    from django.utils.cache import add_never_cache_headers

    from apps.annual.editor import scope
    from apps.governance.models import OwnerState

    user = request.user
    if not (user.is_authenticated and user.is_active and user.is_superuser):
        raise Http404
    state = get_object_or_404(OwnerState, owner=user)
    choices = scope(state)
    current = get_object_or_404(choices, pk=pk) if pk is not None else None
    if request.headers.get("X-Annual-Edition") == "alternative":
        key = request.GET.get("fecha")
        if not current or key not in chronicle():
            raise Http404
        response = JsonResponse({"day": key, "stories": edition(current)["days"][key]})
    else:
        response = render(
            request,
            "base/annual/index.html",
            {
                **_calendar(request),
                "selector_enabled": bool(
                    current and getattr(settings, "ANNUAL_VISIBLE_INDEX", None)
                ),
                "edition": edition(),
                "desk": True,
                "campaign": current,
                "choices": choices,
            },
        )
    add_never_cache_headers(response)
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
