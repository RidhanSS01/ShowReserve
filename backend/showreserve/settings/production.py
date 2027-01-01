"""Production: fail fast on missing or unsafe configuration, HTTPS-only cookies, HSTS."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env, env_bool, env_int

DEBUG = False

# The development fallbacks for these are silently unsafe, so refuse to start without them.
_REQUIRED = {
    "DJANGO_SECRET_KEY": "signs sessions and sign-up codes",
    "DATABASE_URL": "the fallback is SQLite, which has no row locks",
    "REDIS_URL": "without it each worker counts rate limits separately",
    "TRUSTED_PROXY_COUNT": "wrong values merge or forge client IPs; use 0 if there is no proxy",
}
_missing = [f"{name} ({why})" for name, why in _REQUIRED.items() if not env(name)]
if _missing:
    raise ImproperlyConfigured("Set these in production: " + "; ".join(_missing))
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":  # noqa: F405
    raise ImproperlyConfigured("DATABASE_URL must point to PostgreSQL in production.")
if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("ALLOWED_HOSTS must be set in production.")

# Behind a TLS-terminating proxy (Render, Fly, Railway, nginx, ALB...).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = env_bool("COOKIE_SECURE", True)
CSRF_COOKIE_SECURE = env_bool("COOKIE_SECURE", True)
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 60 * 60 * 24 * 30)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
