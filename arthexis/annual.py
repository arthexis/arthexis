"""Read-only historical edition, curated independently of operational data."""

import json
from functools import cache
from pathlib import Path

from django.shortcuts import render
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
