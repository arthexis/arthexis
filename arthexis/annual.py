"""Read-only historical edition, curated independently of operational data."""

import json
from functools import cache
from pathlib import Path

from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_safe

from arthexis.public_web import public_view


@cache
def _edition():
    return json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))


@public_view
@require_safe
def annual(request):
    """Serve a single calendar so the browser can select the reader's local date."""
    return render(request, "base/annual/index.html", {"edition": _edition()})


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
