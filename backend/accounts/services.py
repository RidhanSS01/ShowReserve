import logging

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from showreserve.errors import Conflict, DomainError, TooManyRequests

from . import emails, otp, wallet
from .models import User, WalletTransaction

logger = logging.getLogger(__name__)


def request_signup_code(email: str) -> None:
    """Email a sign-up code, or an 'account exists' notice. The response is identical either way."""
    # The cooldown applies to every address, registered or not, so it leaks nothing.
    wait = settings.OTP_RESEND_COOLDOWN_SECONDS
    if not cache.add(f"signup-cooldown:{email}", 1, wait):
        raise TooManyRequests(f"Please wait {wait}s before requesting another code.", retry_after=wait)
    # A code is issued for every address, so a wrong guess at sign-up gets the same
    # answer whether or not an account exists. Registered owners never receive it.
    code = otp.issue(email)
    if User.objects.filter(email__iexact=email).exists():
        emails.send_account_exists(email)
    else:
        emails.send_otp(email, code)


def register(*, full_name: str, username: str, email: str, password: str, code: str) -> User:
    candidate = User(username=username, email=email, full_name=full_name)
    try:
        validate_password(password, user=candidate)
    except DjangoValidationError as exc:
        raise DomainError(" ".join(exc.messages), code="weak_password", status=422) from exc

    if User.objects.filter(username__iexact=username).exists():
        raise Conflict("Username is already taken.", code="username_taken")

    otp_id = otp.verify(email, code)  # commits failed attempts on its own
    if User.objects.filter(email__iexact=email).exists():
        # Only reachable by guessing the code that was never sent: answer like any wrong code.
        raise DomainError("Invalid verification code.", code="otp_invalid")

    try:
        with transaction.atomic():
            otp.consume(otp_id)
            user = User.objects.create_user(
                username=username, email=email, password=password, full_name=full_name
            )
            wallet.credit(user.pk, settings.SIGNUP_BONUS_COINS, WalletTransaction.Kind.SIGNUP_BONUS)
    except IntegrityError as exc:  # lost a race against an identical sign-up
        raise Conflict("That username or email was just registered.", code="already_registered") from exc

    logger.info("auth.registered user=%s", user.pk)
    return user
