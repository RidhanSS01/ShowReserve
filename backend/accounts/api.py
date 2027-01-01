"""Auth and wallet: /api/v1/auth/... and /api/v1/wallet/...

Session-cookie auth with CSRF protection suits a first-party web app: the cookie
is HttpOnly (no token in localStorage for XSS to steal) and every state-changing
request, including sign-up and sign-in, must pass the CSRF check.
"""

import logging
import math

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from ninja import Router, Status
from ninja.pagination import paginate
from ninja.security import django_auth
from ninja.utils import check_csrf

from showreserve import idempotency
from showreserve.errors import Forbidden, InvalidCredentials, TooManyRequests
from showreserve.schemas import Page
from showreserve.throttles import per_ip, per_user

from . import services, wallet
from .schemas import (
    BalanceOut,
    CodeRequestIn,
    LoginIn,
    MessageOut,
    SignupIn,
    UserOut,
    WalletTransactionOut,
)

logger = logging.getLogger(__name__)
router = Router()
wallet_router = Router(auth=django_auth)


def require_csrf(request) -> None:
    """Ninja only checks CSRF inside auth classes; do it explicitly for anonymous writes."""
    if check_csrf(request) is not None:
        raise Forbidden("CSRF check failed. Refresh the page and try again.", code="csrf_failed")


@router.get("/csrf", response={204: None})
def csrf_cookie(request):
    """Sets the csrftoken cookie that the web app echoes back in X-CSRFToken."""
    get_token(request)
    return Status(204, None)


@router.post("/signup/code", response=MessageOut, throttle=per_ip("signup_code", "3/m", "15/h"))
def signup_code(request, payload: CodeRequestIn):
    require_csrf(request)
    services.request_signup_code(payload.email)
    return {"message": "If this email can be used to sign up, a code is on its way."}


@router.post("/signup", response={201: MessageOut}, throttle=per_ip("signup", "10/m", "40/h"))
def signup(request, payload: SignupIn):
    require_csrf(request)
    services.register(**payload.dict())
    return Status(201, {"message": "Account created. Please sign in."})


@router.post("/session", response=UserOut, throttle=per_ip("signin", "10/m", "60/h"))
def sign_in(request, payload: LoginIn):
    require_csrf(request)
    user = authenticate(request, username=payload.identifier.strip(), password=payload.password)
    if user is None:
        logger.info("auth.signin_failed")
        if wait := getattr(request, "login_retry_after", None):
            raise TooManyRequests(
                f"Too many sign-in attempts for this account. Try again in {math.ceil(wait / 60)} min.",
                retry_after=wait,
                code="login_locked",
            )
        raise InvalidCredentials("Wrong username, email or password.")
    login(request, user)  # rotates the session key and CSRF token (prevents session fixation)
    logger.info("auth.signin user=%s", user.pk)
    return user


@router.delete("/session", response={204: None}, auth=django_auth)
def sign_out(request):
    logout(request)
    return Status(204, None)


@router.get("/me", response=UserOut, auth=django_auth)
def me(request):
    return request.user


@wallet_router.post("/top-up", response=BalanceOut, throttle=per_user("topup", "5/m"))
def top_up(request, key: idempotency.KeyHeader = None):
    """Refill the wallet to the default amount (once every 10 minutes)."""
    return idempotency.run(request, key, BalanceOut, lambda: {"balance": wallet.top_up(request.user)})


@wallet_router.get("/transactions", response=list[WalletTransactionOut])
@paginate(Page)
def transactions(request):
    """Your coin ledger, newest first."""
    return request.user.wallet_transactions.all()
