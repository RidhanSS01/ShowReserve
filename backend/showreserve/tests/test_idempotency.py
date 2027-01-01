"""Retrying a request with the same Idempotency-Key must not run it twice."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.utils import timezone

from accounts import wallet
from accounts.models import IdempotencyKey, WalletTransaction
from bookings.models import Booking, Seat, SeatHold
from bookings.tests.test_concurrency import race

pytestmark = pytest.mark.django_db
Kind = WalletTransaction.Kind


def post(client, path, data=None, key=None):
    headers = {} if key is None else {"Idempotency-Key": key}
    return client.post(f"/api/v1{path}", data or {}, content_type="application/json", headers=headers)


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def web(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def hold_request(show, seat):
    return {"show_id": show.pk, "seat_ids": [seat("A1")]}


def test_repeated_hold_returns_the_first_hold(web, hold_request):
    first = post(web, "/holds", hold_request, "k1")
    with patch("bookings.api.timezone.now", return_value=timezone.now() + timedelta(seconds=100)):
        again = post(web, "/holds", hold_request, "k1")
    assert (first.status_code, again.status_code) == (201, 201)
    first, again = first.json(), again.json()
    # The countdown must keep running, or the page would promise more time than is left.
    assert first.pop("seconds_left") - again.pop("seconds_left") == pytest.approx(100, abs=2)
    assert again == first
    assert SeatHold.objects.count() == 1


def test_without_a_key_nothing_changes(web, hold_request):
    assert post(web, "/holds", hold_request).status_code == 201
    assert post(web, "/holds", hold_request).json()["code"] == "hold_exists"
    assert not IdempotencyKey.objects.exists()


def test_repeated_top_up_succeeds_and_pays_once(web, user):
    wallet.debit(user.pk, 500, Kind.BOOKING_PAYMENT)
    responses = [post(web, "/wallet/top-up", key="k1") for _ in range(3)]
    assert [(r.status_code, r.json()) for r in responses] == [(200, {"balance": 1500})] * 3
    assert WalletTransaction.objects.filter(kind=Kind.TOP_UP).count() == 1
    assert post(web, "/wallet/top-up", key="k2").status_code == 429  # a new key is a new top-up


def test_repeated_confirm_returns_the_same_booking(web, hold_request):
    hold = post(web, "/holds", hold_request).json()
    first, again = (post(web, f"/holds/{hold['id']}/confirm", key="k1") for _ in range(2))
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert Booking.objects.count() == 1


def test_a_key_belongs_to_one_request(web, hold_request, seat):
    assert post(web, "/holds", hold_request, "k1").status_code == 201
    for path, data in [("/holds", hold_request | {"seat_ids": [seat("A2")]}), ("/wallet/top-up", None)]:
        response = post(web, path, data, "k1")
        assert (response.status_code, response.json()["code"]) == (422, "idempotency_key_reused")


def test_a_key_belongs_to_one_user(web, client, make_user, hold_request, seat):
    first = post(web, "/holds", hold_request, "k1").json()
    client.force_login(make_user("bob"))
    second = post(client, "/holds", hold_request | {"seat_ids": [seat("A2")]}, "k1")
    assert second.status_code == 201
    assert second.json()["id"] != first["id"]


def test_a_refused_request_can_be_retried_with_the_same_key(web, user, hold_request):
    wallet.debit(user.pk, 1450, Kind.BOOKING_PAYMENT)
    hold = post(web, "/holds", hold_request).json()
    assert post(web, f"/holds/{hold['id']}/confirm", key="k1").status_code == 402
    wallet.credit(user.pk, 1000, Kind.TOP_UP)
    assert post(web, f"/holds/{hold['id']}/confirm", key="k1").status_code == 200


def test_confirming_an_expired_hold_still_frees_its_seats(web, hold_request):
    hold = post(web, "/holds", hold_request).json()
    past = timezone.now() - timedelta(seconds=1)
    SeatHold.objects.update(expires_at=past)
    Seat.objects.filter(status="held").update(held_until=past)
    assert post(web, f"/holds/{hold['id']}/confirm", key="k1").status_code == 410
    assert not SeatHold.objects.exists()
    assert not Seat.objects.filter(status="held").exists()


def test_a_crash_leaves_neither_the_key_nor_the_effect(web, user):
    wallet.debit(user.pk, 500, Kind.BOOKING_PAYMENT)
    with patch.object(IdempotencyKey, "save", autospec=True, side_effect=_crash_on_second_save()):
        assert post(web, "/wallet/top-up", key="k1").status_code == 500
    user.refresh_from_db()
    assert user.balance == 1000
    assert post(web, "/wallet/top-up", key="k1").json() == {"balance": 1500}


def _crash_on_second_save():
    """Fail while storing the response: after the action ran, before the commit."""
    save = IdempotencyKey.save

    def side_effect(self, **kwargs):
        if "update_fields" in kwargs:
            raise RuntimeError("worker died")
        save(self, **kwargs)

    return side_effect


@pytest.mark.parametrize("key", ["", "x" * 129, "has space", "naïve"])
def test_malformed_keys_are_refused(web, key):
    assert post(web, "/wallet/top-up", key=key).status_code == 422


def test_the_header_is_documented(client):
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    for path in ("/holds", "/holds/{hold_id}/confirm", "/wallet/top-up"):
        parameters = paths[f"/api/v1{path}"]["post"]["parameters"]
        assert ("Idempotency-Key", "header", False) in [(p["name"], p["in"], p["required"]) for p in parameters]


def test_old_keys_are_deleted(user):
    for key, age in [("old", 25), ("recent", 23)]:
        entry = IdempotencyKey.objects.create(user=user, key=key, fingerprint="x")
        IdempotencyKey.objects.filter(pk=entry.pk).update(created_at=timezone.now() - timedelta(hours=age))
    call_command("delete_old_idempotency_keys")
    assert [k.key for k in IdempotencyKey.objects.all()] == ["recent"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="needs PostgreSQL row locking")
@pytest.mark.parametrize("action", ["hold", "confirm", "top_up"])
def test_simultaneous_duplicates_run_once_and_all_succeed(web, user, hold_request, action):
    path, data = {"hold": ("/holds", hold_request), "top_up": ("/wallet/top-up", None)}.get(action, (None, None))
    if action == "top_up":
        wallet.debit(user.pk, 500, Kind.BOOKING_PAYMENT)
    if action == "confirm":
        path = f"/holds/{post(web, '/holds', hold_request).json()['id']}/confirm"

    def send():
        client = Client()
        client.cookies = web.cookies
        return post(client, path, data, "k1")

    responses = race(*[send] * 8)
    assert {r.status_code for r in responses} == {201 if action == "hold" else 200}
    assert len({r.json().get("id", r.json().get("balance")) for r in responses}) == 1
    ledger = WalletTransaction.objects.filter(user=user)
    assert ledger.count() == {"hold": 1, "confirm": 2, "top_up": 3}[action]
    assert IdempotencyKey.objects.count() == 1
