import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from ninja.responses import NinjaJSONEncoder


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    # Never assign directly: use accounts.wallet so every change is recorded in the ledger.
    balance = models.IntegerField(default=0, editable=False)

    REQUIRED_FIELDS = ["email", "full_name"]

    class Meta:
        constraints = [
            # Last line of defence: the database refuses a negative balance even if
            # application code has a bug.
            models.CheckConstraint(condition=Q(balance__gte=0), name="user_balance_non_negative"),
            models.UniqueConstraint(Lower("email"), name="user_email_ci_unique"),
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.username


class EmailOTP(models.Model):
    """A one-time code emailed during sign-up. Only an HMAC of the code is stored."""

    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "email OTP"

    def __str__(self) -> str:
        return f"OTP for {self.email} @ {self.created_at:%Y-%m-%d %H:%M}"


class WalletTransaction(models.Model):
    """Append-only coin ledger. Invariant: user.balance == sum(amount) for that user."""

    class Kind(models.TextChoices):
        SIGNUP_BONUS = "signup_bonus", "Sign-up bonus"
        TOP_UP = "top_up", "Top-up"
        BOOKING_PAYMENT = "booking_payment", "Booking payment"
        REFUND = "refund", "Refund"

    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="wallet_transactions")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.IntegerField(help_text="Positive for credits, negative for debits.")
    balance_after = models.IntegerField()
    reference = models.CharField(max_length=32, blank=True, help_text="e.g. booking id")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "-created_at"], name="wallet_user_recent_idx")]
        constraints = [
            models.CheckConstraint(condition=~Q(amount=0), name="wallet_amount_non_zero"),
            models.CheckConstraint(condition=Q(balance_after__gte=0), name="wallet_balance_after_non_negative"),
        ]

    def __str__(self) -> str:
        return f"{self.user} {self.kind} {self.amount:+d}"


class IdempotencyKey(models.Model):
    """A request that already took effect, and its response. See showreserve.idempotency."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=128)
    fingerprint = models.CharField(max_length=64, help_text="SHA-256 of the method, path and body")
    response = models.JSONField(null=True, encoder=NinjaJSONEncoder)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="idempotency_key_once_per_user")]

    def __str__(self) -> str:
        return f"{self.key} ({self.user_id})"
