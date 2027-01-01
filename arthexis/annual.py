"""Read-only historical edition, curated independently of operational data."""

import re
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.paginator import EmptyPage, Paginator
from django.http import Http404, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_safe
from django.views.decorators.vary import vary_on_cookie

from apps.annual.almanac import almanac
from apps.annual.atlas import RESOURCES, contextual_links
from apps.annual.bitacoras import entries_for, links_for_reader
from apps.annual.feed import edition
from apps.annual.models import Bitacora, SubscriberBitacora
from apps.annual.news_map import news_map
from apps.annual.reading import reading_links
from apps.annual.updates import updates
from arthexis.public_web import public_view
from arthexis.terminal import reader_can_view, visible_dossiers


def _day_path(month, day):
    try:
        date(1967, int(month), int(day))
    except ValueError as exc:
        raise Http404 from exc
    return reverse("annual-day", args=(month, day))


@public_view
@require_safe
@never_cache
@vary_on_cookie
def annual(request, month=None, day=None):
    """Serve a single calendar so the browser can select the reader's local date."""
    canonical = _day_path(month, day) if month else reverse("annual-1967")
    query = request.GET.copy()
    legacy = query.get("fecha")
    if legacy is not None:
        if not month and re.fullmatch(r"[0-9]{2}-[0-9]{2}", legacy) and legacy != "02-29":
            canonical = _day_path(legacy[:2], legacy[3:])
        if month or canonical != reverse("annual-1967"):
            del query["fecha"]
            return HttpResponsePermanentRedirect(canonical + ("?" + query.urlencode() if query else ""))
    anchors = {}
    paper = edition(anchors=anchors)
    return render(request, "base/annual/index.html", {
        "canonical": canonical, "anchors": anchors,
        "cover_price": getattr(settings, "ANNUAL_COVER_PRICE", None),
        "edition": paper, "almanac": almanac(),
        "context_links": reading_links(paper["days"], anchors, contextual_links()),
        "bitacora_links": links_for_reader(),
    })


@public_view
@require_safe
def latest(request):
    """Paginate all public articles by their most recent editorial change."""
    raw = request.GET.get("page", "1")
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 8:
        raise Http404
    try:
        page = Paginator(updates(), 25).page(int(raw))
    except EmptyPage as exc:
        raise Http404 from exc
    return render(request, "base/annual/updates.html", {"page": page})


@public_view
@require_safe
def atlas(request, month=None, day=None):
    """Read-only catalogue independent of reader identity and campaign state."""
    return render(request, "base/annual/atlas.html", {
        "map": news_map(request.GET.get("sin_punto", "1")),
        "show_unplaced": "sin_punto" in request.GET,
        "return_path": _day_path(month, day) if month else reverse("annual-1967"),
        "resources": sorted(RESOURCES, key=lambda r: (r.country, r.place, r.title)),
        "kinds": sorted({r.kind for r in RESOURCES}),
    })


@public_view
@require_safe
@never_cache
@vary_on_cookie
def bitacoras(request, slug=None):
    """Separate retrospective biographies from the dated 1967 editions."""
    logs = Bitacora.objects.filter(published=True)
    context = {"terminal_reader": reader_can_view(request.user)}
    if slug is None:
        context["logs"] = logs
        if context["terminal_reader"]:
            context["subscriber_logs"] = SubscriberBitacora.objects.filter(owner__is_active=True)
    else:
        current = get_object_or_404(logs, slug=slug)
        context.update(bitacora=current, entries=entries_for(current))
        if context["terminal_reader"]:
            context["dossier"] = visible_dossiers(request.user).filter(bitacora=current).prefetch_related("abilities").first()
    response = render(request, "base/annual/bitacoras.html", context)
    if context["terminal_reader"]:
        response["X-Robots-Tag"] = "noindex, nofollow"
        response["Referrer-Policy"] = "no-referrer"
    return response


_FONT_DIR = Path(__file__).with_name("annual_fonts")
_FONTS = frozenset({
    "alfa-slab-one-latin-400-normal",
    "oswald-latin-600-normal",
    "source-serif-4-latin-400-normal",
    "archivo-narrow-latin-600-normal",
})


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
    response = render(request, "base/annual/index.html", {
        "selector_enabled": bool(current and getattr(settings, "ANNUAL_VISIBLE_INDEX", None)),
        "edition": edition(current), "desk": True, "campaign": current, "choices": choices})
    add_never_cache_headers(response)
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
