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

    from apps.workflows.monitor_routes import websocket_urlpatterns as monitor_urlpatterns

    monitor = AuthMiddlewareStack(URLRouter(monitor_urlpatterns))
    return ProtocolTypeRouter(
        {
            "http": django_asgi_application,
            "websocket": AllowedHostsOriginValidator(monitor) if settings.PUBLIC_WEB else monitor,
        }
    )


application = build_application()
