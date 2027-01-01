"""The single API instance: routers, error handling, health check.

Interactive OpenAPI docs: /api/docs
"""

import logging

from django.db import connection
from django.http import Http404
from ninja import NinjaAPI
from ninja.errors import HttpError, Throttled, ValidationError

from accounts.api import router as auth_router
from accounts.api import wallet_router
from assistant.api import router as assistant_router
from bookings.api import router as bookings_router
from catalog.api import router as catalog_router
from showreserve.admin_api import router as admin_router
from showreserve.errors import DomainError
from showreserve.middleware import get_request_id
from showreserve.throttles import per_ip

logger = logging.getLogger(__name__)

api = NinjaAPI(
    title="ShowReserve API",
    version="1.0.0",
    description=(
        "Movie seat reservation API: catalog, time-boxed seat holds, "
        "wallet payments with a ledger, and cancellations with refunds."
    ),
    urls_namespace="api",
    throttle=per_ip("global", "20/s"),
)

api.add_router("/auth", auth_router, tags=["auth"])
api.add_router("/wallet", wallet_router, tags=["wallet"])
api.add_router("", catalog_router, tags=["catalog"])
api.add_router("", bookings_router, tags=["bookings"])
api.add_router("/assistant", assistant_router, tags=["assistant"])
api.add_router("/admin", admin_router, tags=["admin"])


def _error(request, status: int, message: str, code: str, **extra):
    body = {"code": code, "message": message, **extra}
    return api.create_response(request, body, status=status)


@api.exception_handler(DomainError)
def handle_domain_error(request, exc: DomainError):
    response = _error(request, exc.status, exc.message, exc.code)
    retry_after = getattr(exc, "retry_after", None)
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response


@api.exception_handler(ValidationError)
def handle_validation_error(request, exc: ValidationError):
    first = exc.errors[0] if exc.errors else {}
    field = ".".join(str(part) for part in first.get("loc", [])[1:]) or "request"
    message = f"{field}: {first.get('msg', 'invalid value')}"
    return _error(request, 422, message, "validation_error")


@api.exception_handler(Throttled)
def handle_throttled(request, exc: Throttled):
    response = _error(request, 429, "Too many requests. Please slow down.", "throttled")
    if exc.wait:
        response["Retry-After"] = str(int(exc.wait) + 1)
    return response


@api.exception_handler(HttpError)
def handle_http_error(request, exc: HttpError):
    code = "unauthenticated" if exc.status_code == 401 else "http_error"
    return _error(request, exc.status_code, exc.message, code)


@api.exception_handler(Http404)
def handle_not_found(request, exc):
    return _error(request, 404, "Not found.", "not_found")


@api.exception_handler(Exception)
def handle_unexpected(request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.path)
    return _error(
        request, 500, "Something went wrong on our side.", "internal_error",
        request_id=get_request_id(),
    )


@api.get("/health", tags=["ops"], auth=None)
def health(request):
    """Liveness and readiness check for load balancers and container orchestrators."""
    connection.ensure_connection()
    return {"status": "ok", "database": connection.vendor}
