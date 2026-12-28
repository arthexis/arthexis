"""Anonymous, self-contained Protoscopio exhibit."""

from django.shortcuts import render
from django.views.decorators.http import require_safe

from arthexis.public_web import public_view


@public_view
@require_safe
def particle(request):
    """Serve the approved v2 instrument without loading external resources."""
    response = render(request, "base/particle/index.html")
    response["Content-Security-Policy"] = (
        "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "form-action 'none'; style-src 'unsafe-inline'; "
        "script-src 'sha256-A4ho1cVawrwCQJPMi490tC5YYUW5qtoJKwGdsm9Xpd8='"
    )
    return response
