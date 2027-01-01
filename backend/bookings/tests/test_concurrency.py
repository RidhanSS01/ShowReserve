"""Real races between threads. Needs PostgreSQL row locks, so skipped on SQLite:

    DATABASE_URL=postgresql://localhost/showreserve pytest
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import connection, transaction
from django.utils import timezone

from accounts import wallet
from accounts.models import WalletTransaction
from bookings import services
from bookings.models import Booking, Seat, SeatHold
from catalog.models import Show
from showreserve.errors import DomainError, Gone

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


@pytest.fixture
def background():
    """background(call) runs `call` in another thread and returns once it is waiting for a lock
    held by this test's open transaction, which makes the interleaving deterministic."""
    pool = ThreadPoolExecutor(1)

    def run(call):
        try:
            return call()
        finally:
            connection.close()

    def start(call):
        future = pool.submit(run, call)
        deadline = time.monotonic() + 5
        with connection.cursor() as cursor:
            while time.monotonic() < deadline:
                cursor.execute(
                    "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE NOT granted"
                    " AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
                )
                if cursor.fetchone()[0]:
                    return future
                time.sleep(0.01)
        raise AssertionError("the background call never blocked on this transaction")

    yield start
    pool.shutdown()


def book(user, show, *seat_ids):
    return services.confirm_hold(user, services.hold_seats(user, show.pk, list(seat_ids)).pk)


def test_show_cancellation_survives_a_customer_cancelling_first(make_user, show, seat, background):
    alice, bob = make_user("alice"), make_user("bob")
    book(alice, show, seat("A1"))
    bobs = book(bob, show, seat("A2"))
    with transaction.atomic():
        services.cancel_booking(bobs.pk, user=bob)
        cancelling = background(lambda: services.cancel_show(show.pk))

    assert cancelling.result() == 1  # only Alice was left to refund
    show.refresh_from_db()
    alice.refresh_from_db()
    bob.refresh_from_db()
    assert show.is_cancelled
    assert (alice.balance, bob.balance) == (1500, 1480)


def test_show_cancellation_does_not_deadlock_with_a_customer(make_user, show, seat, background):
    """One user, two bookings: both sides need the same booking row and the same wallet row."""
    user = make_user()
    first = book(user, show, seat("A1"))
    book(user, show, seat("A2"))
    with transaction.atomic():
        Booking.objects.select_for_update().get(pk=first.pk)  # how cancel_booking starts
        cancelling = background(lambda: services.cancel_show(show.pk))
        services.cancel_booking(first.pk, user=user)

    assert cancelling.result() == 1
    user.refresh_from_db()
    assert user.balance == 1480  # 80% for the self-cancelled booking, 100% for the other


def test_swapping_expired_seats_does_not_deadlock(make_user, show, seat, settings):
    settings.MAX_UNPAID_HOLDS_PER_SHOW = 100  # this test re-holds on purpose
    alice, bob = make_user("alice"), make_user("bob")
    a1, a2 = seat("A1"), seat("A2")
    for _ in range(5):
        SeatHold.objects.all().delete()
        services.hold_seats(alice, show.pk, [a1])
        services.hold_seats(bob, show.pk, [a2])
        past = timezone.now() - timedelta(seconds=1)
        SeatHold.objects.update(expires_at=past)
        Seat.objects.filter(status="held").update(held_until=past)
        results = race(
            lambda: services.hold_seats(alice, show.pk, [a2]),
            lambda: services.hold_seats(bob, show.pk, [a1]),
        )
        assert len(won(results)) == 2


@pytest.mark.parametrize("wait_on", ["show", "seat"])
def test_hold_expiring_while_payment_waits_is_not_charged(make_user, show, seat, settings, background, wait_on):
    settings.SEAT_HOLD_TTL_SECONDS = 1
    alice, bob = make_user("alice"), make_user("bob")
    a1, a2 = seat("A1"), seat("A2")
    hold = services.hold_seats(alice, show.pk, [a1, a2])
    with transaction.atomic():
        if wait_on == "show":
            Show.objects.select_for_update(no_key=True).get(pk=show.pk)
        else:
            Seat.objects.select_for_update().get(pk=a1)
        paying = background(lambda: services.confirm_hold(alice, hold.pk))
        time.sleep(max(0, (hold.expires_at - timezone.now()).total_seconds()) + 0.05)
        services.hold_seats(bob, show.pk, [a1])  # Bob takes one of Alice's two lapsed seats

    with pytest.raises(Gone):
        paying.result()
    alice.refresh_from_db()
    assert alice.balance == 1500
    assert not Booking.objects.exists()
    assert Seat.objects.get(pk=a1).hold.user_id == bob.pk


def test_two_scanners_admit_a_ticket_once(make_user, show, seat):
    user = make_user()
    booking = book(user, show, seat("A1"))
    Show.objects.filter(pk=show.pk).update(starts_at=timezone.now() + timedelta(minutes=30))
    results = race(*[lambda: services.check_in(booking.pk) for _ in range(8)])
    assert len(won(results)) == 1


def test_a_ticket_is_never_both_used_and_refunded(make_user, show, seat):
    user = make_user()
    Show.objects.filter(pk=show.pk).update(starts_at=timezone.now() + timedelta(minutes=30))
    booking = book(user, show, seat("A1"))
    results = race(lambda: services.check_in(booking.pk), lambda: services.cancel_booking(booking.pk, user=user))
    assert len(won(results)) == 1
    booking.refresh_from_db()
    assert (booking.status == "cancelled") != (booking.checked_in_at is not None)
