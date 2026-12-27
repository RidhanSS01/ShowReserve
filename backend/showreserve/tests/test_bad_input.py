"""Malformed input is the client's mistake (4xx), never a server error (500).

SQLite accepts some of this silently; PostgreSQL is what rejects NUL and huge numbers.
"""

import pytest

from accounts import otp

NUL = "a\x00b"
MOVIE = {"title": "T", "description": "D", "duration_minutes": 10, "language": "L", "genres": ["G"]}
SIGNUP = {"full_name": "Sam", "username": "sam", "email": "sam@example.com", "password": "Str0ng!pass"}

pytestmark = pytest.mark.django_db


@pytest.fixture
def root(client, make_user):
    client.raise_request_exception = False
    client.force_login(make_user("root", is_superuser=True, is_staff=True))
    return client


@pytest.mark.parametrize(("path", "body"), [
    ("/holds", {"show_id": 1, "seat_ids": ["abc"]}),
    ("/holds", {"show_id": 1, "seat_ids": [NUL]}),
    ("/auth/session", {"identifier": NUL, "password": "x"}),
    ("/admin/movies", {**MOVIE, "title": NUL}),
    ("/admin/movies", {**MOVIE, "description": NUL}),
    ("/admin/movies", {**MOVIE, "language": NUL}),
    ("/admin/movies", {**MOVIE, "genres": [NUL]}),
    ("/holds/a%00b/confirm", {}),
    ("/bookings/a%00b/cancel", {}),
    ("/bookings/a%00b/email", {}),
    ("/admin/bookings/a%00b/cancel", {}),
    ("/admin/bookings/a%00b/check-in", {}),
])
def test_bad_post_is_422(root, path, body):
    response = root.post(f"/api/v1{path}", body, content_type="application/json")
    assert (response.status_code, response.json()["code"]) == (422, "validation_error")


@pytest.mark.parametrize("path", [
    "/bookings/a%00b", "/tickets/a%00b", f"/bookings?offset={10**30}", f"/bookings?limit={10**30}",
    f"/wallet/transactions?offset={10**30}",
])
def test_bad_get_is_422(root, path):
    assert root.get(f"/api/v1{path}").status_code == 422


def test_bad_hold_id_on_release_is_422(root):
    assert root.delete("/api/v1/holds/a%00b").status_code == 422


def test_nul_in_a_name_is_refused_even_with_a_valid_code(root):
    body = {**SIGNUP, "full_name": NUL, "code": otp.issue(SIGNUP["email"])}
    assert root.post("/api/v1/auth/signup", body, content_type="application/json").status_code == 422


@pytest.mark.parametrize("starts_at", ["9999-12-31T18:00:00Z", "9999-12-31T23:59:00Z"])
def test_show_with_an_absurd_date_is_422(root, show, starts_at):
    body = {"movie_id": show.movie_id, "screen_number": 1, "starts_at": starts_at, "base_price": 5}
    assert root.post("/api/v1/admin/shows", body, content_type="application/json").status_code == 422
