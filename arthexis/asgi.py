"""ASGI configuration for Arthexis."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")

application = get_asgi_application()
