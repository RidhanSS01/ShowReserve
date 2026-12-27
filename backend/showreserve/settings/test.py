"""Test settings.

SQLite in memory by default (fast). Point DATABASE_URL at PostgreSQL to also run
the concurrency tests, which need real row-level locking:

    DATABASE_URL=postgresql://localhost/showreserve pytest
"""

from .base import *  # noqa: F403
from .base import database_from_url, env

SECRET_KEY = "test-secret-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

_db_url = env("DATABASE_URL", "")
DATABASES = {
    "default": database_from_url(_db_url if _db_url.startswith("postgres") else "sqlite:///:memory:")
}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
API_THROTTLING_ENABLED = False
SEARCH_EMBEDDINGS = False  # no 220 MB model in unit tests; test_embeddings.py turns it on where needed
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]  # noqa: F405
LOGGING["root"]["level"] = "WARNING"  # noqa: F405
