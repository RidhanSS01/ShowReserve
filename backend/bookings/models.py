import secrets
import string
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from catalog.models import Show

_ALPHABET = string.ascii_letters + string.digits


def generate_token(length: int = 16) -> str:
    """Unguessable id (~95 bits). Booking ids double as capability URLs for ticket QR codes."""
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


class SeatHold(models.Model):
    """A short-lived reservation of seats while the user pays (a "draft booking")."""

    id = models.CharField(primary_key=True, max_length=16, default=generate_token, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="seat_holds")
    show = models.ForeignKey(Show, on_delete=models.CASCADE, related_name="holds")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            # One open hold per user, enforced by the database. This stops one
            # account from locking many shows' seats at once.
            models.UniqueConstraint(fields=["user"], name="seathold_one_per_user"),
        ]

    def __str__(self) -> str:
        return f"Hold {self.id} by {self.user_id} until {self.expires_at:%H:%M:%S}"


class Seat(models.Model):
    """One sellable seat for one show (seat inventory)."""

    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        HELD = "held", "Held"
        BOOKED = "booked", "Booked"

    class Type(models.TextChoices):
        STANDARD = "standard", "Standard"
        PREMIUM = "premium", "Premium"
        VIP = "vip", "VIP"
        DISABLED = "disabled", "Not a seat (aisle/gap)"

    uuid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    show = models.ForeignKey(Show, on_delete=models.CASCADE, related_name="seats")
    label = models.CharField(max_length=8, help_text="e.g. A12")
    row = models.CharField(max_length=2)
    col = models.PositiveSmallIntegerField()
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.STANDARD)
    price = models.PositiveIntegerField(help_text="Coins, fixed when the show is created")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.AVAILABLE)
    hold = models.ForeignKey(SeatHold, on_delete=models.SET_NULL, null=True, blank=True, related_name="seats")
    held_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["row", "col"]
        indexes = [models.Index(fields=["show", "status"], name="seat_show_status_idx")]
        constraints = [
            models.UniqueConstraint(fields=["show", "label"], name="seat_show_label_unique"),
            # A seat is held exactly when it points at a hold with an expiry.
            models.CheckConstraint(
                condition=(
                    Q(status="held", hold__isnull=False, held_until__isnull=False)
                    | (~Q(status="held") & Q(hold__isnull=True, held_until__isnull=True))
                ),
                name="seat_hold_fields_consistent",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.label} ({self.status})"


class Booking(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.CharField(primary_key=True, max_length=16, default=generate_token, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings")
    show = models.ForeignKey(Show, on_delete=models.PROTECT, related_name="bookings")
    # Unique: confirming the same hold twice returns the first booking (idempotency).
    hold_id = models.CharField(max_length=16, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    total_amount = models.PositiveIntegerField()
    refund_amount = models.PositiveIntegerField(default=0)
    # Snapshot for tickets/history, independent of later catalog edits.
    movie_title = models.CharField(max_length=255)
    show_time = models.DateTimeField()
    seat_labels = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)  # set once, when staff admit the holder

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="booking_user_recent_idx"),
            models.Index(fields=["show", "status"], name="booking_show_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(refund_amount__lte=models.F("total_amount")), name="booking_refund_lte_total"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.id} {self.movie_title} ({self.status})"


class BookingSeat(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="items")
    seat = models.ForeignKey(Seat, on_delete=models.PROTECT, related_name="booking_items")
    price = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            # Partial unique index: a seat can be in at most ONE active booking.
            # Even a bug in the service layer cannot double-sell a seat.
            models.UniqueConstraint(fields=["seat"], condition=Q(is_active=True), name="seat_sold_at_most_once"),
        ]


@receiver(pre_delete, sender=SeatHold)
def free_held_seats(sender, instance, **kwargs):
    """However a hold is deleted (service, admin, cascade), free its seats in ONE update."""
    Seat.objects.filter(hold=instance).update(status=Seat.Status.AVAILABLE, hold=None, held_until=None)
