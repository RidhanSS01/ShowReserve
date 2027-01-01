"""Transactional emails. Every interpolated value is HTML-escaped."""

import logging
import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils.html import escape

from showreserve.errors import DomainError

logger = logging.getLogger(__name__)

_LAYOUT = """
<div style="max-width:520px;margin:auto;font-family:Arial,sans-serif;background:#f6f6f8;
            padding:24px;border-radius:10px;border:1px solid #e4e4e7">
  <h2 style="color:#18181b;text-align:center;margin-top:0">&#127916; ShowReserve</h2>
  <div style="background:#fff;padding:20px;border-radius:8px;color:#3f3f46;font-size:15px">{body}</div>
  <p style="text-align:center;color:#a1a1aa;font-size:12px;margin-top:16px">
    ShowReserve is a demo app. Coins have no monetary value.
  </p>
</div>
"""


def send(to: str, subject: str, text: str, html_body: str, attachments: tuple = ()) -> None:
    message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [to])
    message.attach_alternative(_LAYOUT.format(body=html_body), "text/html")
    for attachment in attachments:
        message.attach(attachment)
    try:
        message.send()
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("email.send_failed to=%s subject=%r error=%s", to, subject, exc)
        raise DomainError(
            "We couldn't send the email right now. Please try again shortly.",
            code="email_unavailable",
            status=503,
        ) from exc


def send_otp(email: str, code: str) -> None:
    minutes = settings.OTP_TTL_SECONDS // 60
    send(
        email,
        "Your ShowReserve verification code",
        f"Your ShowReserve verification code is {code}. It expires in {minutes} minutes.",
        f"""<p>Your verification code is:</p>
            <p style="font-size:28px;font-weight:bold;letter-spacing:6px;text-align:center;
                      background:#f4f4f5;padding:12px;border-radius:8px">{escape(code)}</p>
            <p style="color:#71717a;font-size:13px">It expires in {minutes} minutes.
               If you didn't request it, you can ignore this email.</p>""",
    )


def send_account_exists(email: str) -> None:
    """Sent instead of a code when the address is already registered.

    The API response is identical either way, so the sign-up endpoint cannot be
    used to find out which emails have accounts. Only the inbox owner learns it.
    """
    login_url = f"{settings.FRONTEND_URL}/signin"
    send(
        email,
        "You already have a ShowReserve account",
        f"Someone tried to sign up with this email, but it already has an account. Log in at {login_url}",
        f"""<p>Someone (hopefully you) tried to create a ShowReserve account with this email,
               but it already has one.</p>
            <p><a href="{escape(login_url)}">Log in instead</a>. If this wasn't you, no action is needed.</p>""",
    )
