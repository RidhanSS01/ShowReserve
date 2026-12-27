"""A ticket admits its holder once: one screenshot must not get several people in."""

from datetime import timedelta

import pytest
from django.utils import timezone

from bookings import services
from catalog.models import Show
from showreserve.errors import Conflict

pytestmark = pytest.mark.django_db


def starts_in(show, **delta):
    start = timezone.now() + timedelta(**delta)
    Show.objects.filter(pk=show.pk).update(starts_at=start, ends_at=start + timedelta(hours=2))


@pytest.fixture
def booking(make_user, show, seat):
    user = make_user()
    return services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)


@pytest.fixture
def staff(client, make_user):
    client.force_login(make_user("root", is_superuser=True, is_staff=True))

    def scan(booking_id):
        return client.post(f"/api/v1/admin/bookings/{booking_id}/check-in")

    return scan


def test_a_ticket_works_once(client, staff, booking, show):
    starts_in(show, minutes=30)
    first = staff(booking.pk)
    assert first.status_code == 200, first.json()
    assert first.json()["checked_in_at"]

    second = staff(booking.pk)
    assert (second.status_code, second.json()["code"]) == (409, "already_checked_in")
    assert client.get(f"/api/v1/tickets/{booking.pk}").json()["checked_in_at"] == first.json()["checked_in_at"]


def test_only_admins_can_check_in(client, make_user, booking, show):
    starts_in(show, minutes=30)
    url = f"/api/v1/admin/bookings/{booking.pk}/check-in"
    assert client.post(url).status_code == 401
    client.force_login(make_user("bob"))
    assert client.post(url).status_code == 403
    booking.refresh_from_db()
    assert booking.checked_in_at is None


@pytest.mark.parametrize("delta", [{"hours": 2}, {"hours": -3}], ids=["too early", "show over"])
def test_check_in_is_closed_outside_the_show_window(staff, booking, show, delta):
    starts_in(show, **delta)
    response = staff(booking.pk)
    assert (response.status_code, response.json()["code"]) == (409, "check_in_closed")


def test_cancelled_and_unknown_tickets_are_refused(staff, booking, show):
    services.cancel_booking(booking.pk, user=booking.user)
    starts_in(show, minutes=30)
    assert staff(booking.pk).json()["code"] == "booking_cancelled"
    assert staff("nope").status_code == 404


def test_a_used_ticket_cannot_be_refunded_by_the_customer(booking, show):
    starts_in(show, minutes=30)  # still before the 20 minute cancellation cutoff
    services.check_in(booking.pk)
    with pytest.raises(Conflict) as refused:
        services.cancel_booking(booking.pk, user=booking.user)
    assert refused.value.code == "already_checked_in"

    services.cancel_show(show.pk)  # but if the cinema cancels, the money still comes back
    booking.user.refresh_from_db()
    assert booking.user.balance == 1500
