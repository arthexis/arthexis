"""Root URL configuration."""

from django.contrib import admin
from django.http import HttpResponseGone, JsonResponse
from django.urls import path, re_path

from apps.annual.selector_view import selector
from arthexis import intercal, operator_login, password_recovery
from arthexis.annual import annual, annual_font, annual_font_licenses, atlas, bitacoras, desk, latest
from arthexis.markdown_site import markdown_document
from arthexis.particle import particle
from arthexis.public_web import home, public_view, readiness
from arthexis.terminal import (siddhi_library, subscriber_bitacora, subscriber_entry, subscriber_profile,
                               terminal_login, terminal_logout)


@public_view
def health(request):
    """Return a dependency-light HTTP liveness response."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    re_path(r"^(?:webhooks/github/work|workbench/(?:drive|workflows|inventory|packages|infrastructure|workspace|designer|products|capabilities|inbox|search))(/.*)?$", lambda request, *args: HttpResponseGone()),
    path("particle", particle, name="particle"),
    path("uranus", intercal.uranus, name="uranus"),
    path("uranus/ui/<str:filename>", intercal.uranus),
    path("intercal", intercal.editor, name="intercal"),
    path("intercal-67", intercal.editor),
    path("intercal/ui/<str:filename>", intercal.editor),
    path(f"intercal/{intercal.REVISION}/<path:member>", intercal.asset),
    path("1967", annual, name="annual-1967"),
    re_path(r"^1967/(?P<month>[0-9]{2})/(?P<day>[0-9]{2})$", annual, name="annual-day"),
    re_path(r"^1967/(?P<month>[0-9]{2})/(?P<day>[0-9]{2})/atlas$", atlas, name="annual-day-atlas"),
    path("1967/actualizaciones", latest, name="annual-updates"),
    path("1967/atlas", atlas, name="annual-atlas"),
    path("1967/terminal/acceso", terminal_login, name="terminal-login"),
    path("1967/terminal/salir", terminal_logout, name="terminal-logout"),
    path("1967/terminal/perfil", subscriber_profile, name="terminal-profile"),
    path("1967/terminal/perfil/evento", subscriber_entry, name="terminal-entry-new"),
    path("1967/terminal/perfil/evento/<int:pk>", subscriber_entry, name="terminal-entry-edit"),
    path("1967/terminal/bitacoras/<uuid:slug>", subscriber_bitacora, name="terminal-subscriber-bitacora"),
    path("1967/terminal/siddhis", siddhi_library, name="terminal-siddhis"),
    path("1967/terminal/siddhis/<slug:siddhi>", siddhi_library, name="terminal-siddhi"),
    path("1967/bitacoras", bitacoras, name="annual-bitacoras"),
    path("1967/bitacoras/<slug:slug>", bitacoras, name="annual-bitacora"),
    path("1967/mesa", desk),
    path("1967/mesa/<int:pk>/destinos", selector, name="annual-selector"),
    path("1967/mesa/<int:pk>", desk),
    path("1967/fonts/<slug:font>.woff2", annual_font, name="annual-font"),
    path("1967/fonts/OFL.txt", annual_font_licenses, name="annual-font-licenses"),
    path("", home, name="markdown-home"),
    path("health/", health, name="health"),
    path("_public-web-ready/", readiness, name="public-web-ready"),
    *password_recovery.urlpatterns,
    path("workbench/operator-login/", operator_login.pair, name="operator-login"),
    path("workbench/", admin.site.urls),
    re_path(r"^(?P<document>.+\.md)$", markdown_document, name="markdown-document"),
]
