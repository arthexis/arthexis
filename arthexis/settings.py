"""Settings for the small, clone-local Arthexis 2.0 foundation."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("ARTHEXIS_DATA_DIR", BASE_DIR / "var"))
DATABASE_PATH = Path(os.environ.get("ARTHEXIS_DATABASE_PATH", DATA_DIR / "db.sqlite3"))

SECRET_KEY = os.environ.get(
    "ARTHEXIS_SECRET_KEY", "development-only-change-before-deploy"
)
DEBUG = os.environ.get("ARTHEXIS_DEBUG", "0") == "1"
PUBLIC_WEB = os.environ.get("ARTHEXIS_PUBLIC_WEB", "0") == "1"
if PUBLIC_WEB:
    if DEBUG or SECRET_KEY == "development-only-change-before-deploy":
        raise RuntimeError("Public web requires production settings")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_REFERRER_POLICY = "strict-origin"
    PASSWORD_RESET_TIMEOUT = 1800
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"recovery": {"()": "arthexis.request_logging.RecoveryLogFilter"}},
        "handlers": {"safe_console": {"class": "logging.StreamHandler", "filters": ["recovery"]}},
        "root": {"handlers": ["safe_console"], "level": "INFO"},
        "loggers": {
            "django": {"handlers": ["safe_console"], "level": "INFO", "propagate": False},
            "django.server": {"handlers": ["safe_console"], "level": "INFO", "propagate": False},
        },
    }
    AUTH_PASSWORD_VALIDATORS = [
        {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
         "OPTIONS": {"min_length": 12}},
        {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
        {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
        {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    ]
DEFAULT_ADMIN_EMAIL = os.environ.get("ARTHEXIS_DEFAULT_ADMIN_EMAIL", "")
RECOVERY_ORIGIN = os.environ.get("ARTHEXIS_RECOVERY_ORIGIN", "")
RECOVERY_EMAIL_ENABLED = os.environ.get("ARTHEXIS_RECOVERY_EMAIL_ENABLED", "0") == "1"
EMAIL_HOST = os.environ.get("ARTHEXIS_EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("ARTHEXIS_EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("ARTHEXIS_EMAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("ARTHEXIS_EMAIL_PASSWORD", "")
EMAIL_USE_SSL = os.environ.get("ARTHEXIS_EMAIL_SECURITY", "starttls") == "ssl"
EMAIL_USE_TLS = not EMAIL_USE_SSL
EMAIL_TRANSPORT_ENABLED = os.environ.get("ARTHEXIS_EMAIL_ENABLED", "0") == "1"
if PUBLIC_WEB:
    EMAIL_BACKEND = "arthexis.mail_transport.ConfiguredSMTPBackend"
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ.get("ARTHEXIS_EMAIL_FROM", "")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("ARTHEXIS_ALLOWED_HOSTS", "0.0.0.0").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "arthexis.admin_config.ArthexisAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.base",
    "apps.cards",
    "apps.celery",
    "apps.configuration",
    "apps.demand",
    "apps.deployments",
    "apps.energy",
    "apps.events",
    "apps.governance",
    "apps.integrations",
    "apps.recovery",
    "apps.nodes",
    "apps.ocpp",
    "apps.sigils",
    "apps.workflows",
]

MIDDLEWARE = [
    "arthexis.request_logging.RequestOriginLoggingMiddleware",
    "arthexis.url_normalization.OptionalTrailingSlashMiddleware",
    "arthexis.admin_cache.AdminNoStoreMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "arthexis.public_web.PublicWebBoundary",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "arthexis.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "arthexis.wsgi.application"
ASGI_APPLICATION = "arthexis.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATABASE_PATH,
    },
}

if not PUBLIC_WEB:
    AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = Path(os.environ.get("ARTHEXIS_STATIC_ROOT", BASE_DIR.parent / "static"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CHANNEL_REDIS_URL = os.environ.get("ARTHEXIS_CHANNEL_REDIS_URL", "")
OCPP_ENROLLMENT_TOKEN_HASH = os.environ.get("ARTHEXIS_OCPP_ENROLLMENT_TOKEN_HASH", "")
OCPP_TRUSTED_CHARGER_INTERFACE = os.environ.get(
    "ARTHEXIS_OCPP_TRUSTED_CHARGER_INTERFACE", "eth0"
)
OCPP_HEARTBEAT_INTERVAL_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_HEARTBEAT_INTERVAL_SECONDS", "300")
)
OCPP_PRESENCE_LEASE_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_PRESENCE_LEASE_SECONDS", "900")
)
OCPP_PRESENCE_HEARTBEAT_MULTIPLIER = int(
    os.environ.get("ARTHEXIS_OCPP_PRESENCE_HEARTBEAT_MULTIPLIER", "3")
)
OCPP_PRESENCE_MIN_LEASE_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_PRESENCE_MIN_LEASE_SECONDS", "60")
)
OCPP_PRESENCE_MAX_LEASE_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_PRESENCE_MAX_LEASE_SECONDS", "3600")
)
OCPP_REPLAY_STALE_SECONDS = int(os.environ.get("ARTHEXIS_OCPP_REPLAY_STALE_SECONDS", "300"))
OCPP_REPLAY_WINDOW_SECONDS = int(os.environ.get("ARTHEXIS_OCPP_REPLAY_WINDOW_SECONDS", "900"))
OCPP_METER_VALUE_BATCH_SIZE = int(
    os.environ.get("ARTHEXIS_OCPP_METER_VALUE_BATCH_SIZE", "100")
)
EVENT_DISPATCH_BATCH_SIZE = int(
    os.environ.get("ARTHEXIS_EVENT_DISPATCH_BATCH_SIZE", "100")
)
OCPP_MAX_CONNECTIONS = int(os.environ.get("ARTHEXIS_OCPP_MAX_CONNECTIONS", "256"))
OCPP_WEBSOCKET_CONNECT_TIMEOUT_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_WEBSOCKET_CONNECT_TIMEOUT_SECONDS", "10")
)
OCPP_WEBSOCKET_PING_INTERVAL_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_WEBSOCKET_PING_INTERVAL_SECONDS", "30")
)
OCPP_WEBSOCKET_PING_TIMEOUT_SECONDS = int(
    os.environ.get("ARTHEXIS_OCPP_WEBSOCKET_PING_TIMEOUT_SECONDS", "30")
)
CHANNEL_LAYERS = {
    "default": (
        {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [CHANNEL_REDIS_URL]},
        }
        if CHANNEL_REDIS_URL
        else {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    ),
}

CELERY_BROKER_URL = os.environ.get("ARTHEXIS_CELERY_BROKER_URL", "memory://")
CELERY_RESULT_BACKEND = os.environ.get(
    "ARTHEXIS_CELERY_RESULT_BACKEND", "cache+memory://"
)
CELERY_BEAT_SCHEDULE = {
    "events-dispatch-pending": {
        "task": "events.dispatch_pending",
        "schedule": 30,
    },
    "ocpp-refresh-stale-connections": {
        "task": "ocpp.maintenance.refresh_stale_connections",
        "schedule": 3600,
    },
    "ocpp-reconcile-meter-energy": {
        "task": "ocpp.maintenance.reconcile_meter_energy",
        "schedule": 60,
    },
    "ocpp-reconcile-session-operations": {
        "task": "ocpp.maintenance.reconcile_session_operations",
        "schedule": 60,
    },
}

GWAY_MAIL = {
    "origin": os.environ.get("ARTHEXIS_GWAY_MAIL_ORIGIN", ""),
    "ca": os.environ.get("ARTHEXIS_GWAY_MAIL_CA", ""),
    "cert": os.environ.get("ARTHEXIS_GWAY_MAIL_CERT", ""),
    "key": os.environ.get("ARTHEXIS_GWAY_MAIL_KEY", ""),
}

MAIL_PROVIDER_MODE = os.environ.get("ARTHEXIS_MAIL_PROVIDER_MODE", "smtp")
if PUBLIC_WEB and MAIL_PROVIDER_MODE == "gway":
    EMAIL_BACKEND = "arthexis.mail_provider.GWayEmailBackend"
