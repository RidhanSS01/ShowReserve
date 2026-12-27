"""Booking workflow: hold -> confirm (pay) -> [check in | cancel (refund)].

Seat state machine:

    available --hold--> held --confirm--> booked --cancel--> available
        ^                  |
        +---expire/release-+

Concurrency strategy (works on PostgreSQL READ COMMITTED; no app-level locks):

* hold_seats() claims seats with ONE conditional UPDATE:
      UPDATE seat SET status='held', ... WHERE id IN (...) AND (available OR hold expired)
  and requires rowcount == number of requested seats, otherwise the whole
  transaction rolls back. If two users race for seat A1, the second UPDATE blocks
  on the row lock, then Postgres re-checks the WHERE clause against the committed
  row, sees 'held', and skips it. Exactly one user wins.
* Expired holds are reclaimed lazily inside that same UPDATE, so correctness never
  depends on a cron job running on time. `release_expired_holds` only tidies up.
* confirm_hold() locks the hold row (SELECT ... FOR UPDATE), debits the wallet with
  a conditional UPDATE (accounts.wallet), and inserts BookingSeat rows guarded
  by a partial unique index, all in one transaction.
* Every flow here takes its locks in one global order, so none can deadlock another:
      show -> hold -> booking -> seats (by primary key) -> user (wallet)
* Confirming the same hold twice returns the existing booking (idempotent), so a
  double-click or a client retry after a timeout never charges twice.
"""

import logging
import math
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from accounts import wallet
from accounts.models import WalletTransaction
from catalog.models import Show
from showreserve import limits
from showreserve.errors import Conflict, DomainError, Gone, NotFound, TooManyRequests

from .models import Booking, BookingSeat, Seat, SeatHold, generate_token

logger = logging.getLogger(__name__)


def effective_status(seat: Seat, now=None) -> str:
    """What clients should see: a hold that has run out shows as available."""
    if seat.status == Seat.Status.HELD and seat.held_until and seat.held_until <= (now or timezone.now()):
        return Seat.Status.AVAILABLE
    return seat.status


def _natural_key(label: str):
    row = label.rstrip("0123456789")
    return row, int(label[len(row):] or 0)


def _lock_seats(condition: Q) -> list[Seat]:
    """Lock matching seats in primary-key order, so overlapping requests queue instead of deadlocking.

    A transaction must lock every seat it will touch in ONE call: two ordered
    batches are not ordered as a whole.
    """
    return list(Seat.objects.select_for_update().filter(condition).order_by("pk"))


def _release(hold: SeatHold) -> int:
    """Free the seats still owned by `hold` and delete it. Call inside a transaction."""
    _lock_seats(Q(hold=hold))
    freed = Seat.objects.filter(hold=hold, status=Seat.Status.HELD).update(
        status=Seat.Status.AVAILABLE, hold=None, held_until=None
    )
    hold.delete()
    return freed


def _count_unpaid_hold(user, show) -> None:
    """Refuse a user who keeps holding seats for one show without paying. A payment gives the attempt back."""
    subject, window = f"{user.pk}:{show.pk}", settings.UNPAID_HOLD_WINDOW_SECONDS
    if limits.hit("unpaid_hold", subject, window) > settings.MAX_UNPAID_HOLDS_PER_SHOW:
        wait = limits.retry_after("unpaid_hold", subject, window)
        raise TooManyRequests(
            f"You've held seats for this show too many times without paying. Try again in {math.ceil(wait / 60)} min.",
            retry_after=wait,
            code="hold_limit",
        )


def active_hold_for(user):
    return (
        SeatHold.objects.filter(user=user, expires_at__gt=timezone.now())
        .select_related("show__screen", "show__movie__language")
        .prefetch_related("show__movie__genres", "seats")
        .first()
    )


def hold_seats(user, show_id: int, seat_ids: list[UUID | str], *, replace: bool = False) -> SeatHold:
    """Hold seats. `replace` swaps the user's open hold for the new one; if that fails, they keep the old one."""
    seat_ids = list(dict.fromkeys(seat_ids))  # de-duplicate, keep order
    if not seat_ids:
        raise DomainError("Select at least one seat.", status=422)
    if len(seat_ids) > settings.MAX_SEATS_PER_BOOKING:
        raise DomainError(f"You can book at most {settings.MAX_SEATS_PER_BOOKING} seats at once.", status=422)

    now = timezone.now()
    show = Show.objects.filter(pk=show_id, is_cancelled=False).first()
    if show is None:
        raise NotFound("Show not found.")
    if show.starts_at <= now:
        raise Conflict("Bookings for this show are closed.", code="show_started")

    wanted = Q(show=show, uuid__in=seat_ids)
    with transaction.atomic():
        existing = SeatHold.objects.select_for_update().filter(user=user).first()
        if existing is not None:
            if existing.expires_at > now and not replace:
                raise Conflict(
                    "You already have a pending booking. Complete or cancel it first.", code="hold_exists"
                )
            # Old and new seats together: locking them separately deadlocks two
            # users who swap seats.
            _lock_seats(Q(hold=existing) | wanted)
            _release(existing)

        try:
            with transaction.atomic():  # savepoint: a unique violation must not poison the outer tx
                hold = SeatHold.objects.create(
                    id=generate_token(), user=user, show=show,
                    expires_at=now + timedelta(seconds=settings.SEAT_HOLD_TTL_SECONDS),
                )
        except IntegrityError as exc:  # same user, two tabs, same instant
            raise Conflict("You already have a pending booking.", code="hold_exists") from exc

        _lock_seats(wanted)
        claimable = Q(status=Seat.Status.AVAILABLE) | Q(status=Seat.Status.HELD, held_until__lte=now)
        claimed = (
            Seat.objects.filter(wanted)
            .exclude(type=Seat.Type.DISABLED)
            .filter(claimable)
            .update(status=Seat.Status.HELD, hold=hold, held_until=hold.expires_at)
        )
        if claimed != len(seat_ids):
            # Raising rolls back the hold and every seat claimed above.
            raise Conflict(
                "Some of the selected seats were just taken. Please pick again.", code="seats_unavailable"
            )
        # Counted only once the seats are ours, so losing a race costs nothing.
        _count_unpaid_hold(user, show)

    logger.info("booking.hold_created hold=%s user=%s show=%s seats=%d", hold.pk, user.pk, show.pk, claimed)
    return active_hold_for(user)


def release_hold(user, hold_id: str) -> None:
    with transaction.atomic():
        hold = SeatHold.objects.select_for_update().filter(pk=hold_id, user=user).first()
        if hold is None:
            raise NotFound("Pending booking not found.")
        _release(hold)
    logger.info("booking.hold_released hold=%s user=%s", hold_id, user.pk)


def confirm_hold(user, hold_id: str) -> Booking:
    replay = Booking.objects.filter(hold_id=hold_id, user=user).first()
    if replay is not None:
        return replay  # idempotent retry

    expired = False
    with transaction.atomic():
        # Locking the show first means a payment and a show cancellation can't interleave.
        show_id = SeatHold.objects.filter(pk=hold_id, user=user).values_list("show_id", flat=True).first()
        if show_id is not None:
            Show.objects.select_for_update(no_key=True).filter(pk=show_id).first()
        hold = (
            SeatHold.objects.select_for_update(of=("self",))
            .select_related("show__movie")
            .filter(pk=hold_id, user=user)
            .first()
        )
        if hold is None:
            # A concurrent request with the same hold may have just confirmed it.
            replay = Booking.objects.filter(hold_id=hold_id, user=user).first()
            if replay is not None:
                return replay
            raise NotFound("Pending booking not found. It may have expired.")

        seats = _lock_seats(Q(hold=hold, status=Seat.Status.HELD))
        # Read the clock only once every lock is held. Taken any earlier, the hold
        # could expire while we wait, lose some seats to another user, and still be
        # charged for the rest.
        now = timezone.now()
        if hold.expires_at <= now:
            _release(hold)
            expired = True
        else:
            show = hold.show
            if show.is_cancelled or show.starts_at <= now:
                raise Conflict("This show is no longer available for booking.", code="show_unavailable")
            if not seats:
                raise Gone("Your seat hold is no longer valid. Please select seats again.", code="hold_expired")

            total = sum(seat.price for seat in seats)
            booking = Booking.objects.create(
                id=generate_token(),
                user=user,
                show=show,
                hold_id=hold.pk,
                total_amount=total,
                movie_title=show.movie.title,
                show_time=show.starts_at,
                seat_labels=" ".join(sorted((s.label for s in seats), key=_natural_key)),
            )
            # Raises PaymentRequired on insufficient funds -> everything above rolls back.
            wallet.debit(user.pk, total, WalletTransaction.Kind.BOOKING_PAYMENT, reference=booking.pk)
            BookingSeat.objects.bulk_create([BookingSeat(booking=booking, seat=s, price=s.price) for s in seats])
            Seat.objects.filter(pk__in=[s.pk for s in seats]).update(
                status=Seat.Status.BOOKED, hold=None, held_until=None
            )
            hold.delete()

    if expired:  # raised after commit so the release above is persisted
        raise Gone("Your seat hold expired. Please select seats again.", code="hold_expired")

    limits.forgive("unpaid_hold", f"{user.pk}:{booking.show_id}")
    logger.info("booking.confirmed booking=%s user=%s amount=%d", booking.pk, user.pk, total)
    return booking


def cancel_booking(booking_id: str, *, user=None, refund_percent: int | None = None,
                   enforce_cutoff: bool = True) -> Booking:
    """Cancel a confirmed booking, free its seats and refund the wallet.

    user=None means an admin/system cancellation (any booking, no ownership check).
    """
    refund_percent = settings.CANCELLATION_REFUND_PERCENT if refund_percent is None else refund_percent
    with transaction.atomic():
        booking = Booking.objects.select_for_update(of=("self",)).select_related("show").filter(pk=booking_id).first()
        if booking is None or (user is not None and booking.user_id != user.pk):
            raise NotFound("Booking not found.")
        if booking.status == Booking.Status.CANCELLED:
            raise Conflict("This booking is already cancelled.", code="already_cancelled")
        if user is not None and booking.checked_in_at:
            raise Conflict("This ticket has already been used.", code="already_checked_in")
        cutoff = timedelta(minutes=settings.CANCELLATION_CUTOFF_MINUTES)
        if enforce_cutoff and booking.show.starts_at - timezone.now() < cutoff:
            raise Conflict(
                f"Too late to cancel: less than {settings.CANCELLATION_CUTOFF_MINUTES} minutes to showtime.",
                code="too_late_to_cancel",
            )

        refund = booking.total_amount * refund_percent // 100  # integer coins, rounded down
        seat_ids = list(booking.items.filter(is_active=True).values_list("seat_id", flat=True))
        _lock_seats(Q(pk__in=seat_ids))
        booking.items.filter(is_active=True).update(is_active=False)
        Seat.objects.filter(pk__in=seat_ids, status=Seat.Status.BOOKED).update(status=Seat.Status.AVAILABLE)
        booking.status = Booking.Status.CANCELLED
        booking.refund_amount = refund
        booking.cancelled_at = timezone.now()
        booking.save(update_fields=["status", "refund_amount", "cancelled_at"])
        if refund:
            wallet.credit(booking.user_id, refund, WalletTransaction.Kind.REFUND, reference=booking.pk)

    logger.info("booking.cancelled booking=%s refund=%d by=%s", booking.pk, refund, "user" if user else "admin")
    return booking


def check_in(booking_id: str) -> Booking:
    """Staff: admit the holder of a ticket. Each ticket works once."""
    booking = Booking.objects.select_related("show").filter(pk=booking_id).first()
    if booking is None:
        raise NotFound("Ticket not found.")
    now = timezone.now()
    opens = booking.show.starts_at - timedelta(minutes=settings.CHECK_IN_OPENS_MINUTES)
    if booking.status == Booking.Status.CONFIRMED and not opens <= now <= booking.show.ends_at:
        raise Conflict(
            f"Check-in is open from {timezone.localtime(opens):%d %b %H:%M} until the show ends.",
            code="check_in_closed",
        )
    # One conditional UPDATE, so two scanners (or a scan racing a cancellation) cannot both succeed.
    admitted = Booking.objects.filter(
        pk=booking.pk, status=Booking.Status.CONFIRMED, checked_in_at__isnull=True
    ).update(checked_in_at=now)
    booking.refresh_from_db()
    if not admitted:
        if booking.status == Booking.Status.CANCELLED:
            raise Conflict("This booking was cancelled.", code="booking_cancelled")
        raise Conflict(
            f"This ticket was already used at {timezone.localtime(booking.checked_in_at):%H:%M}.",
            code="already_checked_in",
        )
    logger.info("booking.checked_in booking=%s", booking.pk)
    return booking


def cancel_show(show_id: int) -> int:
    """Admin: cancel a show, refund every booking in full, release all holds. Returns refunds issued."""
    with transaction.atomic():
        show = Show.objects.select_for_update(no_key=True).filter(pk=show_id).first()
        if show is None:
            raise NotFound("Show not found.")
        if show.is_cancelled:
            raise Conflict("This show is already cancelled.", code="already_cancelled")
        show.is_cancelled = True
        show.save(update_fields=["is_cancelled"])
        holds = list(SeatHold.objects.select_for_update().filter(show=show))
        # Lock the bookings before refunding any. If a customer is cancelling one right
        # now, this waits for them and then skips it, instead of failing half-way.
        # Refunds go in user order so two show cancellations lock wallets in the same order.
        booking_ids = list(
            Booking.objects.select_for_update()
            .filter(show=show, status=Booking.Status.CONFIRMED)
            .order_by("user_id", "pk")
            .values_list("pk", flat=True)
        )
        _lock_seats(Q(show=show))
        for hold in holds:
            _release(hold)
        for booking_id in booking_ids:
            cancel_booking(booking_id, refund_percent=100, enforce_cutoff=False)
    logger.info("booking.show_cancelled show=%s refunds=%d", show_id, len(booking_ids))
    return len(booking_ids)


def release_expired_holds(batch_size: int = 500) -> int:
    """Housekeeping: delete expired holds and free their seats. Safe to run concurrently."""
    released = 0
    now = timezone.now()
    for hold_id in SeatHold.objects.filter(expires_at__lte=now).values_list("pk", flat=True)[:batch_size]:
        with transaction.atomic():
            hold = SeatHold.objects.select_for_update(skip_locked=True).filter(pk=hold_id, expires_at__lte=now).first()
            if hold is not None:
                _release(hold)
                released += 1
    return released
