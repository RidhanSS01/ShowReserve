"""Settings shared by every environment.

Environment modules (development, production, test) import * from here and
override what differs. All configuration comes from environment variables so the
same image runs everywhere (12-factor style).
"""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from corsheaders.defaults import default_headers
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/

# Real environment variables win over .env (important inside containers).
load_dotenv(BASE_DIR / ".env", override=False)


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value not in (None, "") else default


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def database_from_url(url: str) -> dict:
    """Parse DATABASE_URL. Supports postgres(ql):// and sqlite:/// URLs."""
    parsed = urlparse(url)
    if parsed.scheme in {"sqlite", "sqlite3"}:
        name = parsed.path[1:] or ":memory:"
        if name != ":memory:" and not name.startswith("/"):
            name = str(BASE_DIR / name)
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": name}
    if parsed.scheme in {"postgres", "postgresql"}:
        options = {key: values[-1] for key, values in parse_qs(parsed.query).items()}
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": parsed.username or "",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "",
            "PORT": str(parsed.port or ""),
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": options,
        }
    raise ValueError(f"Unsupported DATABASE_URL scheme: {parsed.scheme!r}")


SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "ninja",
    "accounts",
    "catalog",
    "bookings",
    "assistant",
]

MIDDLEWARE = [
    "showreserve.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "showreserve.urls"
WSGI_APPLICATION = "showreserve.wsgi.application"
ASGI_APPLICATION = "showreserve.asgi.application"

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

DATABASES = {"default": database_from_url(env("DATABASE_URL") or "sqlite:///db.sqlite3")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Shared cache: required for rate limiting to work across multiple gunicorn workers.
if env("REDIS_URL"):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": env("REDIS_URL"),
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["accounts.auth_backends.EmailOrUsernameBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# The SPA reads the CSRF cookie and echoes it in the X-CSRFToken header.
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL") or EMAIL_HOST_USER or "ShowReserve <no-reply@showreserve.local>"

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("TIME_ZONE", "Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "showreserve.middleware.RequestIDLogFilter"}},
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s %(name)s [req=%(request_id)s] %(message)s",
        },
    },
    "handlers": {
        # Log to stdout: containers and PaaS platforms collect it from there.
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
            "filters": ["request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {
        "django": {"level": "WARNING", "propagate": True},
        "django.request": {"level": "ERROR", "propagate": True},
    },
}

# ---------------------------------------------------------------------------
# ShowReserve business rules (one place to tune them; tests rely on these names).
# ---------------------------------------------------------------------------
FRONTEND_URL = env("FRONTEND_URL", "http://localhost:5173")

SEAT_HOLD_TTL_SECONDS = env_int("SEAT_HOLD_TTL_SECONDS", 5 * 60)
MAX_SEATS_PER_BOOKING = env_int("MAX_SEATS_PER_BOOKING", 10)
CANCELLATION_CUTOFF_MINUTES = 20
CANCELLATION_REFUND_PERCENT = 80
SHOW_TURNAROUND_MINUTES = 20  # cleaning time between two shows on the same screen

SIGNUP_BONUS_COINS = 1500
TOP_UP_TARGET_COINS = 1500
TOP_UP_COOLDOWN_SECONDS = 10 * 60

# Stops one account from blocking seats for free by holding and releasing them over and over.
MAX_UNPAID_HOLDS_PER_SHOW = env_int("MAX_UNPAID_HOLDS_PER_SHOW", 3)
UNPAID_HOLD_WINDOW_SECONDS = 60 * 60

# Per account, on top of the per-IP rate limit. A successful sign-in resets the count.
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 15 * 60

CHECK_IN_OPENS_MINUTES = 60  # how long before showtime tickets can be checked in

# Search by meaning. Needs `manage.py embed_movies` once; until then search uses keywords only.
SEARCH_EMBEDDINGS = env_bool("SEARCH_EMBEDDINGS", True)
EMBEDDING_CACHE_DIR = env("EMBEDDING_CACHE_DIR") or BASE_DIR / ".models"

# Booking assistant. Off until a provider is chosen; see assistant/providers.py.
ASSISTANT_PROVIDER = env("ASSISTANT_PROVIDER", "")
ASSISTANT_MODEL = env("ASSISTANT_MODEL") or "qwen3.5:4b"
ASSISTANT_OLLAMA_URL = env("ASSISTANT_OLLAMA_URL") or "http://127.0.0.1:11434"
ASSISTANT_TIMEOUT_SECONDS = 50  # for one answer; nginx gives up after 60

OTP_TTL_SECONDS = 10 * 60
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60

# Set to False in tests to turn off per-endpoint throttles.
API_THROTTLING_ENABLED = True

# How many reverse proxies sit in front of the app. Rate limiting identifies the
# client by IP; with ninja's default (None) it trusts the whole X-Forwarded-For
# header, which any client can forge to dodge rate limits. 0 = use REMOTE_ADDR.
NINJA_NUM_PROXIES = env_int("TRUSTED_PROXY_COUNT", 0)
