"""Email one-time codes for sign-up.

* 6-digit random code, stored only as an HMAC (a database leak exposes no codes).
* Expires after OTP_TTL_SECONDS and locks after OTP_MAX_ATTEMPTS wrong guesses.
  That caps brute force at 5 guesses per code, not rate-limit-many.
* Requesting a new code invalidates older ones. Resends have a cooldown.

verify() and consume() are separate on purpose. A failed attempt must be
committed even though the request fails, and consuming the code must happen in
the same transaction as creating the account (see accounts.services).
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from showreserve.errors import Conflict, DomainError

from .models import EmailOTP


def _hash(email: str, code: str) -> str:
    message = f"{email}:{code}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def issue(email: str) -> str:
    """Create a fresh code for `email` and return it (the caller emails it)."""
    now = timezone.now()
    code = f"{secrets.randbelow(1_000_000):06d}"
    with transaction.atomic():
        EmailOTP.objects.filter(email=email, consumed_at__isnull=True).update(consumed_at=now)
        EmailOTP.objects.create(
            email=email,
            code_hash=_hash(email, code),
            expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        )
    return code


def verify(email: str, code: str) -> int:
    """Check `code` for `email`. Returns the OTP id on success, raises otherwise."""
    otp = EmailOTP.objects.filter(email=email, consumed_at__isnull=True).first()
    if otp is None:
        raise DomainError("No active verification code. Please request a new one.", code="otp_missing")
    if otp.expires_at <= timezone.now():
        raise DomainError("Your verification code has expired. Please request a new one.", code="otp_expired")
    # Spend an attempt BEFORE comparing, in one conditional UPDATE, so parallel
    # guesses cannot all slip past the limit. Committed immediately (autocommit).
    spent = EmailOTP.objects.filter(pk=otp.pk, attempts__lt=settings.OTP_MAX_ATTEMPTS).update(
        attempts=F("attempts") + 1
    )
    if not spent:
        raise DomainError("Too many incorrect attempts. Please request a new code.", code="otp_locked")
    if not hmac.compare_digest(otp.code_hash, _hash(email, code)):
        raise DomainError("Invalid verification code.", code="otp_invalid")
    return otp.pk


def consume(otp_id: int) -> None:
    """Mark the code as used. Call inside the transaction that creates the account."""
    used = EmailOTP.objects.filter(pk=otp_id, consumed_at__isnull=True).update(consumed_at=timezone.now())
    if not used:
        raise Conflict("This verification code was already used.", code="otp_used")
