"""ASGI configuration for Arthexis."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")

django_asgi_application = get_asgi_application()


def build_application():
    """Build HTTP and WebSocket routing after Django initializes its app registry."""
    from django.conf import settings
    from channels.auth import AuthMiddlewareStack
    from channels.security.websocket import AllowedHostsOriginValidator
    from channels.routing import ProtocolTypeRouter, URLRouter

    from apps.ocpp.routes import websocket_urlpatterns
    from apps.workflows.monitor_routes import websocket_urlpatterns as monitor_urlpatterns

    return ProtocolTypeRouter(
        {
            "http": django_asgi_application,
            "websocket": (AllowedHostsOriginValidator(AuthMiddlewareStack(URLRouter(monitor_urlpatterns)))
                          if settings.PUBLIC_WEB else
                          AuthMiddlewareStack(URLRouter(websocket_urlpatterns + monitor_urlpatterns))),
        }
    )


application = build_application()
