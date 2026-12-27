"""Rate limiting helpers built on django-ninja's throttles.

Gotcha this module exists for: ninja keys its cache by throttle *scope*. Two
AnonRateThrottle instances (say "5/m" and "30/h") on one endpoint would share a
single request history and count every request twice. Each limit here gets its
own scope.

Throttle state lives in the Django cache, so production must use a shared cache
(Redis). With per-process memory caches every gunicorn worker would count
separately.
"""

from django.conf import settings
from ninja.throttling import AnonRateThrottle, UserRateThrottle


class _ScopedIPThrottle(AnonRateThrottle):
    def __init__(self, scope: str, rate: str):
        self.scope = scope
        super().__init__(rate)

    def allow_request(self, request) -> bool:
        if not settings.API_THROTTLING_ENABLED:
            return True
        return super().allow_request(request)

    def get_cache_key(self, request):
        # Unlike AnonRateThrottle, limit by IP even for logged-in users.
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class _ScopedUserThrottle(UserRateThrottle):
    def __init__(self, scope: str, rate: str):
        self.scope = scope
        super().__init__(rate)

    def allow_request(self, request) -> bool:
        if not settings.API_THROTTLING_ENABLED:
            return True
        return super().allow_request(request)


def per_ip(name: str, *rates: str) -> list:
    return [_ScopedIPThrottle(f"{name}:ip:{rate}", rate) for rate in rates]


def per_user(name: str, *rates: str) -> list:
    return [_ScopedUserThrottle(f"{name}:user:{rate}", rate) for rate in rates]
