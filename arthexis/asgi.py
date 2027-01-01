"""ASGI configuration for Arthexis."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "arthexis.settings")

from arthexis.database import require_current
from arthexis.settings import DATABASE_PATH

require_current(DATABASE_PATH)
application = get_asgi_application()
