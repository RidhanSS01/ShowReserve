from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

pytestmark = pytest.mark.django_db


def post(client, path, data=None):
    return client.post(f"/api/v1{path}", data or {}, content_type="application/json")


def test_full_booking_journey(client, make_user, show, seat):
    client.force_login(make_user())
    hold = post(client, "/holds", {"show_id": show.pk, "seat_ids": [seat("A1")]})
    assert hold.status_code == 201, hold.json()
    assert hold.json()["total_price"] == 100
    assert 290 < hold.json()["seconds_left"] <= 300
    assert client.get("/api/v1/holds/current").json()["hold"]["id"] == hold.json()["id"]

    booking = post(client, f"/holds/{hold.json()['id']}/confirm").json()
    assert booking["seat_labels"] == "A1"
    assert client.get("/api/v1/bookings").json()["items"][0]["id"] == booking["id"]

    assert post(client, f"/bookings/{booking['id']}/email").status_code == 200
    assert f"/tickets/{booking['id']}" in mail.outbox[0].body  # must match the route in frontend/src/App.jsx

    ticket = client.get(f"/api/v1/tickets/{booking['id']}").json()
    assert ticket["status"] == "confirmed" and "username" not in ticket

    cancelled = post(client, f"/bookings/{booking['id']}/cancel").json()
    assert cancelled["refund_amount"] == 80


def test_other_users_cannot_read_email_or_cancel(client, make_user, show, seat):
    client.force_login(make_user("alice"))
    hold = post(client, "/holds", {"show_id": show.pk, "seat_ids": [seat("A1")]}).json()
    booking = post(client, f"/holds/{hold['id']}/confirm").json()

    client.force_login(make_user("bob"))
    assert client.get(f"/api/v1/bookings/{booking['id']}").status_code == 404
    assert post(client, f"/bookings/{booking['id']}/email").status_code == 404
    assert post(client, f"/bookings/{booking['id']}/cancel").status_code == 404


def test_admin_routes_need_an_admin(client, make_user):
    assert client.get("/api/v1/admin/shows").status_code == 401
    client.force_login(make_user())
    assert client.get("/api/v1/admin/shows").status_code == 403


def test_admin_builds_a_catalog_and_sees_stats(client, make_user):
    client.force_login(make_user("root", is_superuser=True, is_staff=True))
    movie = post(client, "/admin/movies", {
        "title": "Paper Kites", "description": "Siblings and a kite.", "duration_minutes": 100,
        "language": "Telugu", "genres": ["Family"],
    })
    assert movie.status_code == 201, movie.json()
    layout = {"rows": [{"row_label": "A", "seats": [{"id": "A1", "type": "vip"}]}]}
    assert post(client, "/admin/screens", {"number": 3, "layout": layout}).status_code == 201

    start = timezone.now() + timedelta(days=1)
    body = {"movie_id": movie.json()["id"], "screen_number": 3, "starts_at": start.isoformat(), "base_price": 100}
    assert post(client, "/admin/shows", body).status_code == 201
    clash = post(client, "/admin/shows", {**body, "starts_at": (start + timedelta(minutes=110)).isoformat()})
    assert clash.json()["code"] == "show_overlap"

    stats = client.get("/api/v1/admin/shows").json()
    assert (stats[0]["seats_total"], stats[0]["seats_sold"], stats[0]["revenue"]) == (1, 0, 0)
    assert client.delete(f"/api/v1/admin/movies/{movie.json()['id']}").status_code == 409


def test_bad_layout_rejected(client, make_user):
    client.force_login(make_user("root", is_superuser=True))
    layout = {"rows": [{"row_label": "A", "seats": [{"id": "A1"}, {"id": "A1"}]}]}
    assert post(client, "/admin/screens", {"number": 4, "layout": layout}).status_code == 422


def test_health_and_request_id(client):
    response = client.get("/api/v1/health", HTTP_X_REQUEST_ID="abc-123")
    assert response.json()["status"] == "ok"
    assert response["X-Request-ID"] == "abc-123"


def test_catalog_is_public_and_query_count_is_flat(client, show, django_assert_max_num_queries):
    with django_assert_max_num_queries(4):
        assert len(client.get("/api/v1/movies").json()) == 1
