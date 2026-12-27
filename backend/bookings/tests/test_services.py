from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from bookings import services
from bookings.models import Booking, BookingSeat, Seat, SeatHold
from catalog.models import Show
from showreserve.errors import Conflict, DomainError, Gone, NotFound, PaymentRequired


def expire(hold):
    past = timezone.now() - timedelta(seconds=1)
    SeatHold.objects.filter(pk=hold.pk).update(expires_at=past)
    Seat.objects.filter(hold=hold).update(held_until=past)


def balance(user):
    user.refresh_from_db()
    return user.balance


def statuses(*labels):
    return list(Seat.objects.filter(label__in=labels).order_by("label").values_list("status", flat=True))


def test_hold_then_confirm_charges_once_and_books_seats(make_user, show, seat):
    user = make_user()
    hold = services.hold_seats(user, show.pk, [seat("A1"), seat("B1")])
    booking = services.confirm_hold(user, hold.pk)

    assert booking.total_amount == 300  # standard 100 + vip 200
    assert booking.seat_labels == "A1 B1"
    assert balance(user) == 1200
    assert statuses("A1", "B1") == ["booked", "booked"]
    assert not SeatHold.objects.exists()


def test_confirm_is_idempotent(make_user, show, seat):
    user = make_user()
    hold = services.hold_seats(user, show.pk, [seat("A1")])
    first = services.confirm_hold(user, hold.pk)
    second = services.confirm_hold(user, hold.pk)

    assert first.pk == second.pk
    assert Booking.objects.count() == 1
    assert balance(user) == 1400


def test_second_user_cannot_take_held_seats_and_gets_nothing(make_user, show, seat):
    services.hold_seats(make_user("alice"), show.pk, [seat("A1")])
    with pytest.raises(Conflict):
        services.hold_seats(make_user("bob"), show.pk, [seat("A2"), seat("A1")])
    assert statuses("A2") == ["available"]  # all or nothing
    assert SeatHold.objects.count() == 1


def test_expired_hold_is_reclaimed_without_a_scheduler(make_user, show, seat):
    alice, bob = make_user("alice"), make_user("bob")
    stale = services.hold_seats(alice, show.pk, [seat("A1")])
    expire(stale)
    fresh = services.hold_seats(bob, show.pk, [seat("A1")])
    assert [s.label for s in fresh.seats.all()] == ["A1"]
    with pytest.raises(Gone):
        services.confirm_hold(alice, stale.pk)
    assert balance(alice) == 1500


def test_release_expired_holds(make_user, show, seat):
    hold = services.hold_seats(make_user(), show.pk, [seat("A1")])
    expire(hold)
    assert services.release_expired_holds() == 1
    assert statuses("A1") == ["available"]


def test_insufficient_funds_leaves_everything_untouched(make_user, show, seat):
    user = make_user(coins=50)
    hold = services.hold_seats(user, show.pk, [seat("A1")])
    with pytest.raises(PaymentRequired):
        services.confirm_hold(user, hold.pk)
    assert balance(user) == 50
    assert Booking.objects.count() == 0
    assert statuses("A1") == ["held"]  # the user can top up and retry


@pytest.mark.parametrize("labels", [[], ["B2"]], ids=["nothing", "aisle"])
def test_invalid_selection_rejected(make_user, show, seat, labels):
    with pytest.raises(DomainError):
        services.hold_seats(make_user(), show.pk, [seat(x) for x in labels])


def test_seats_must_belong_to_the_show(make_user, show, seat, movie, screen):
    other = services.Show.objects.create(
        movie=movie, screen=screen, base_price=100,
        starts_at=timezone.now() + timedelta(days=5), ends_at=timezone.now() + timedelta(days=5, hours=3),
    )
    with pytest.raises(Conflict):
        services.hold_seats(make_user(), other.pk, [seat("A1")])


def test_seat_limit(make_user, show, seat, settings):
    settings.MAX_SEATS_PER_BOOKING = 2
    with pytest.raises(DomainError):
        services.hold_seats(make_user(), show.pk, [seat("A1"), seat("A2"), seat("A3")])


def test_one_open_hold_per_user(make_user, show, seat):
    user = make_user()
    services.hold_seats(user, show.pk, [seat("A1")])
    with pytest.raises(Conflict):
        services.hold_seats(user, show.pk, [seat("A2")])


def test_started_show_is_closed(make_user, show, seat):
    seat_id = seat("A1")
    Show.objects.filter(pk=show.pk).update(starts_at=timezone.now() - timedelta(minutes=1))
    with pytest.raises(Conflict):
        services.hold_seats(make_user(), show.pk, [seat_id])


def test_cancel_refunds_80_percent_once_and_frees_seats(make_user, show, seat):
    user = make_user()
    booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)
    services.cancel_booking(booking.pk, user=user)
    with pytest.raises(Conflict):
        services.cancel_booking(booking.pk, user=user)

    assert balance(user) == 1480
    assert statuses("A1") == ["available"]
    # and the seat can be sold again
    services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)


def test_cannot_cancel_someone_elses_booking(make_user, show, seat):
    alice = make_user("alice")
    booking = services.confirm_hold(alice, services.hold_seats(alice, show.pk, [seat("A1")]).pk)
    with pytest.raises(NotFound):
        services.cancel_booking(booking.pk, user=make_user("bob"))


def test_cancel_cutoff(make_user, show, seat):
    user = make_user()
    booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)
    Show.objects.filter(pk=show.pk).update(starts_at=timezone.now() + timedelta(minutes=5))
    with pytest.raises(Conflict):
        services.cancel_booking(booking.pk, user=user)


def test_cancelling_a_show_refunds_everyone_in_full(make_user, show, seat):
    alice, bob = make_user("alice"), make_user("bob")
    services.confirm_hold(alice, services.hold_seats(alice, show.pk, [seat("A1")]).pk)
    services.hold_seats(bob, show.pk, [seat("A2")])

    assert services.cancel_show(show.pk) == 1
    assert balance(alice) == 1500
    assert not SeatHold.objects.exists()


def test_deleting_a_user_frees_their_held_seats(make_user, show, seat):
    user = make_user(coins=0)
    services.hold_seats(user, show.pk, [seat("A1")])
    User.objects.filter(pk=user.pk).delete()
    assert statuses("A1") == ["available"]


def test_database_refuses_to_sell_a_seat_twice(make_user, show, seat):
    user = make_user()
    booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)
    with pytest.raises(IntegrityError), transaction.atomic():
        BookingSeat.objects.create(booking=booking, seat=booking.items.get().seat, price=100)
