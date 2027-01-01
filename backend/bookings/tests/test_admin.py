"""The Django admin must not offer a way around the service layer (refunds, seat generation, overlap checks)."""

import pytest
from django.urls import reverse

from accounts.models import User
from bookings import services
from bookings.models import Booking, Seat, SeatHold
from catalog.models import Movie, Screen, Show

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(client, make_user):
    client.force_login(make_user("root", is_superuser=True, is_staff=True))
    return client


def admin_url(obj, action):
    return reverse(f"admin:{obj._meta.app_label}_{obj._meta.model_name}_{action}", args=[obj.pk])


def test_business_records_can_be_viewed_but_not_edited(staff, make_user, show, seat):
    user = make_user()
    booking = services.confirm_hold(user, services.hold_seats(user, show.pk, [seat("A1")]).pk)

    for obj in (booking, show, show.screen, Seat.objects.get(show=show, label="A1")):
        assert staff.get(admin_url(obj, "change")).status_code == 200, obj
        assert staff.post(admin_url(obj, "change"), {"is_cancelled": "on"}).status_code == 403, obj
        assert staff.post(admin_url(obj, "delete"), {"post": "yes"}).status_code == 403, obj

    assert Booking.objects.get().status == "confirmed"
    assert not Show.objects.get().is_cancelled


@pytest.mark.parametrize("model", [Booking, Show, Screen, Seat, SeatHold])
def test_business_records_cannot_be_added(staff, model):
    url = reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_add")
    assert staff.get(url).status_code == 403


def test_movie_details_are_editable_but_archiving_is_not(staff, show):
    movie = show.movie
    response = staff.post(admin_url(movie, "change"), {
        "title": "New title", "description": movie.description, "duration_minutes": movie.duration_minutes,
        "language": movie.language_id, "genres": [g.pk for g in movie.genres.all()], "poster_url": "",
        # an unticked is_active checkbox is simply absent
    })
    assert response.status_code == 302
    movie = Movie.objects.get(pk=movie.pk)
    assert movie.title == "New title"
    assert movie.is_active


def test_deleting_a_hold_frees_its_seats(staff, make_user, show, seat):
    hold = services.hold_seats(make_user(), show.pk, [seat("A1")])
    assert staff.post(admin_url(hold, "delete"), {"post": "yes"}).status_code == 302
    assert Seat.objects.get(show=show, label="A1").status == "available"
    assert User.objects.filter(username="alice").exists()
