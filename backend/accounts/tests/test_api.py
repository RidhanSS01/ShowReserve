import re

import pytest
from django.core import mail
from django.test import Client

from accounts.models import User, WalletTransaction

pytestmark = pytest.mark.django_db


@pytest.fixture
def web():
    """A client that enforces CSRF, like a real browser session."""
    client = Client(enforce_csrf_checks=True)

    def send(method, path, data=None):
        client.get("/api/v1/auth/csrf")
        token = client.cookies["csrftoken"].value
        call = getattr(client, method)
        kwargs = {"HTTP_X_CSRFTOKEN": token}
        if data is not None:
            kwargs.update(data=data, content_type="application/json")
        return call(f"/api/v1{path}", **kwargs)

    send.client = client
    return send


def signup_payload(code, **extra):
    return {"full_name": "Sam Doe", "username": "sam", "email": "sam@example.com",
            "password": "Str0ng!pass", "code": code, **extra}


def request_code(web, email="sam@example.com"):
    assert web("post", "/auth/signup/code", {"email": email}).status_code == 200
    return re.search(r"\b\d{6}\b", mail.outbox[-1].body).group()


def test_signup_sign_in_and_wallet(web):
    code = request_code(web)
    assert web("post", "/auth/signup", signup_payload(code)).status_code == 201
    response = web("post", "/auth/session", {"identifier": "SAM@example.com", "password": "Str0ng!pass"})
    assert response.status_code == 200
    assert response.json()["balance"] == 1500
    ledger = web("get", "/wallet/transactions").json()["items"]
    assert [t["kind"] for t in ledger] == ["signup_bonus"]
    assert web("delete", "/auth/session").status_code == 204
    assert web("get", "/auth/me").status_code == 401


def test_csrf_required_for_anonymous_writes():
    client = Client(enforce_csrf_checks=True)
    response = client.post("/api/v1/auth/session", {"identifier": "a", "password": "b"},
                           content_type="application/json")
    assert response.status_code == 403


def test_weak_password_rejected_by_the_server(web):
    code = request_code(web)
    response = web("post", "/auth/signup", signup_payload(code, password="password"))
    assert response.status_code == 422
    assert not User.objects.exists()


def test_code_locks_after_five_wrong_guesses(web):
    code = request_code(web)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert web("post", "/auth/signup", signup_payload(wrong)).json()["code"] == "otp_invalid"
    assert web("post", "/auth/signup", signup_payload(code)).json()["code"] == "otp_locked"


def test_signup_code_does_not_reveal_registered_emails(web, make_user):
    make_user("taken")
    known = web("post", "/auth/signup/code", {"email": "taken@example.com"})
    unknown = web("post", "/auth/signup/code", {"email": "new@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    again = [web("post", "/auth/signup/code", {"email": e}).status_code
             for e in ("taken@example.com", "new@example.com")]
    assert again == [429, 429]


def test_banned_user_cannot_sign_in(web, make_user):
    user = make_user("mallory")
    User.objects.filter(pk=user.pk).update(is_active=False)
    for identifier in ("mallory", "mallory@example.com"):
        response = web("post", "/auth/session", {"identifier": identifier, "password": "Str0ng!pass"})
        assert response.status_code == 401


def test_top_up_has_a_cooldown(web, make_user):
    make_user("sam", coins=100)
    web("post", "/auth/session", {"identifier": "sam", "password": "Str0ng!pass"})
    assert web("post", "/wallet/top-up").json()["balance"] == 1500
    response = web("post", "/wallet/top-up")
    assert response.status_code == 429
    assert "Retry-After" in response
    total = sum(WalletTransaction.objects.values_list("amount", flat=True))
    assert total == User.objects.get().balance
