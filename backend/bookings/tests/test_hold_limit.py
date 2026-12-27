"""One account must not be able to block seats for free by holding and releasing them forever."""

import time
from datetime import timedelta

import pytest
from django.utils import timezone

from bookings import services
from bookings.models import Seat, SeatHold
from catalog import services as catalog
from showreserve.errors import Conflict, TooManyRequests

pytestmark = pytest.mark.django_db


def hold_and_release(user, show, seat_id, times):
    for _ in range(times):
        services.release_hold(user, services.hold_seats(user, show.pk, [seat_id]).pk)


def test_repeated_unpaid_holds_are_refused(make_user, show, seat):
    hoarder, other = make_user("hoarder", coins=0), make_user("other")
    a1 = seat("A1")
    hold_and_release(hoarder, show, a1, 3)

    with pytest.raises(TooManyRequests) as refused:
        services.hold_seats(hoarder, show.pk, [a1])

    assert refused.value.code == "hold_limit"
    assert 0 < refused.value.retry_after <= 3600
    assert Seat.objects.get(pk=a1).status == "available"  # the refused hold was rolled back
    assert not SeatHold.objects.exists()
    services.hold_seats(other, show.pk, [a1])  # everyone else is unaffected


def test_expired_holds_count_too(make_user, show, seat):
    user = make_user()
    for _ in range(3):
        services.hold_seats(user, show.pk, [seat("A1")])
        past = timezone.now() - timedelta(seconds=1)
        SeatHold.objects.update(expires_at=past)
        Seat.objects.filter(status="held").update(held_until=past)
    with pytest.raises(TooManyRequests):
        services.hold_seats(user, show.pk, [seat("A1")])


def test_paid_holds_do_not_count(make_user, show, seat):
    user = make_user()
    for _ in range(5):
        booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)
        services.cancel_booking(booking.pk, user=user)


def test_paying_does_not_wipe_earlier_unpaid_holds(make_user, show, seat):
    user = make_user()
    hold_and_release(user, show, seat("A1"), 2)
    services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A2")]).pk)
    hold_and_release(user, show, seat("A1"), 1)
    with pytest.raises(TooManyRequests):
        services.hold_seats(user, show.pk, [seat("A1")])


def test_losing_the_race_for_a_seat_does_not_count(make_user, show, seat):
    owner, user = make_user("owner"), make_user("user")
    services.hold_seats(owner, show.pk, [seat("A1")])
    for _ in range(5):
        with pytest.raises(Conflict):
            services.hold_seats(user, show.pk, [seat("A1")])
    services.hold_seats(user, show.pk, [seat("A2")])


def test_limit_is_per_show(make_user, show, seat, movie, screen):
    user = make_user()
    hold_and_release(user, show, seat("A1"), 3)
    later = catalog.create_show(
        movie_id=movie.pk, screen_number=screen.number,
        starts_at=timezone.now() + timedelta(days=3), base_price=100,
    )
    services.hold_seats(user, later.pk, [str(later.seats.get(label="A1").pk)])


def test_limit_lifts_when_the_window_ends(make_user, show, seat, settings):
    settings.UNPAID_HOLD_WINDOW_SECONDS = 1
    user = make_user()
    hold_and_release(user, show, seat("A1"), 3)
    time.sleep(1.1)
    services.hold_seats(user, show.pk, [seat("A1")])


def test_api_answers_429_with_retry_after(client, make_user, show, seat):
    user = make_user()
    hold_and_release(user, show, seat("A1"), 3)
    client.force_login(user)
    response = client.post("/api/v1/holds", {"show_id": show.pk, "seat_ids": [seat("A1")]},
                           content_type="application/json")
    assert (response.status_code, response.json()["code"]) == (429, "hold_limit")
    assert int(response["Retry-After"]) > 0
