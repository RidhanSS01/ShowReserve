"""Domain errors.

Services raise these; one exception handler in showreserve.api turns them into
JSON responses with the right HTTP status. Endpoints therefore contain no
try/except boilerplate, and internal error details never leak to clients.
"""


class DomainError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None, status: int | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status is not None:
            self.status = status


class InvalidCredentials(DomainError):
    status = 401
    code = "invalid_credentials"


class PaymentRequired(DomainError):
    status = 402
    code = "insufficient_funds"


class Forbidden(DomainError):
    status = 403
    code = "forbidden"


class NotFound(DomainError):
    status = 404
    code = "not_found"


class Conflict(DomainError):
    status = 409
    code = "conflict"


class Gone(DomainError):
    status = 410
    code = "gone"


class ServiceUnavailable(DomainError):
    status = 503
    code = "unavailable"


class TooManyRequests(DomainError):
    status = 429
    code = "too_many_requests"

    def __init__(self, message: str, *, retry_after: int | None = None, **kwargs):
        super().__init__(message, **kwargs)
        self.retry_after = retry_after
