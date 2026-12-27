"""Real races between threads. Needs PostgreSQL row locks, so skipped on SQLite:

    DATABASE_URL=postgresql://localhost/showreserve pytest
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connection

from accounts import wallet
from accounts.models import WalletTransaction
from bookings import services
from bookings.models import Booking, SeatHold
from showreserve.errors import DomainError

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="needs PostgreSQL row locking"),
]


def race(*calls):
    """Run the callables at the same instant; return each result or the DomainError raised."""
    barrier = Barrier(len(calls))

    def run(call):
        try:
            barrier.wait()
            return call()
        except DomainError as exc:
            return exc
        finally:
            connection.close()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def won(results):
    return [r for r in results if not isinstance(r, DomainError)]


def test_twenty_users_one_seat_exactly_one_wins(make_user, show, seat):
    users = [make_user(f"user{i}") for i in range(20)]
    seat_id = seat("A1")
    results = race(*[lambda u=u: services.hold_seats(u, show.pk, [seat_id]) for u in users])
    assert len(won(results)) == 1
    assert SeatHold.objects.count() == 1


def test_overlapping_selections_never_deadlock_or_split(make_user, show, seat):
    a1, a2, a3 = seat("A1"), seat("A2"), seat("A3")
    users = [make_user(f"user{i}") for i in range(10)]
    picks = [[a1, a2] if i % 2 else [a3, a2] for i in range(10)]
    results = race(*[lambda u=u, p=p: services.hold_seats(u, show.pk, p) for u, p in zip(users, picks, strict=True)])
    assert len(won(results)) == 1


def test_parallel_confirms_charge_once(make_user, show, seat):
    user = make_user()
    hold = services.hold_seats(user, show.pk, [seat("A1")])
    results = race(*[lambda: services.confirm_hold(user, hold.pk) for _ in range(8)])
    assert len({r.pk for r in won(results)}) == 1
    user.refresh_from_db()
    assert user.balance == 1400
    assert Booking.objects.count() == 1


def test_parallel_cancels_refund_once(make_user, show, seat):
    user = make_user()
    booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)
    results = race(*[lambda: services.cancel_booking(booking.pk, user=user) for _ in range(8)])
    assert len(won(results)) == 1
    user.refresh_from_db()
    assert user.balance == 1480


def test_wallet_cannot_be_overdrawn(make_user):
    user = make_user(coins=100)
    kind = WalletTransaction.Kind.BOOKING_PAYMENT
    results = race(*[lambda: wallet.debit(user.pk, 100, kind) for _ in range(10)])
    assert len(won(results)) == 1
    user.refresh_from_db()
    assert user.balance == 0


def test_payment_racing_show_cancellation_stays_consistent(make_user, show, seat):
    user = make_user()
    hold = services.hold_seats(user, show.pk, [seat("A1")])
    race(lambda: services.confirm_hold(user, hold.pk), lambda: services.cancel_show(show.pk))
    user.refresh_from_db()
    assert user.balance == 1500  # either never charged, or charged and fully refunded
    assert not Booking.objects.filter(status="confirmed").exists()
