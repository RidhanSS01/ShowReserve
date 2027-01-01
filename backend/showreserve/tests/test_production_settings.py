"""Production must refuse to start on the unsafe development fallbacks."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
SAFE = {
    "DJANGO_SECRET_KEY": "not-a-real-secret",
    "DATABASE_URL": "postgresql://user:pass@db/app",
    "REDIS_URL": "redis://redis:6379/0",
    "TRUSTED_PROXY_COUNT": "0",
}


def boot(**overrides):
    # An empty string (not an absent variable) so that a local .env file cannot fill the gap.
    env = {**os.environ, **SAFE, **overrides, "DJANGO_SETTINGS_MODULE": "showreserve.settings.production"}
    return subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"], cwd=BACKEND, env=env, capture_output=True, text=True
    )


def test_boots_with_everything_set():
    result = boot()
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", SAFE)
def test_refuses_to_boot_without(name):
    result = boot(**{name: ""})
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr and name in result.stderr


def test_refuses_sqlite():
    result = boot(DATABASE_URL="sqlite:///db.sqlite3")
    assert result.returncode != 0
    assert "must point to PostgreSQL" in result.stderr
