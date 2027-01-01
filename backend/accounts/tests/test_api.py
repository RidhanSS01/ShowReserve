import re
from unittest.mock import patch

import pytest
from django.core import mail
from django.test import Client

from accounts import otp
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


def test_account_exists_email_links_to_the_sign_in_page(web, make_user):
    make_user("taken")
    web("post", "/auth/signup/code", {"email": "taken@example.com"})
    assert mail.outbox[-1].body.endswith("/signin")  # must match the route in frontend/src/App.jsx


def test_wrong_code_answers_the_same_for_registered_and_new_emails(web, make_user):
    make_user("taken")
    answers = {}
    for email in ("taken@example.com", "new@example.com"):
        web("post", "/auth/signup/code", {"email": email})
        payload = signup_payload("000000", email=email, username="newname")
        with patch.object(otp.hmac, "compare_digest", return_value=False):  # every guess is wrong
            answers[email] = [web("post", "/auth/signup", payload).json() for _ in range(6)]

    assert answers["taken@example.com"] == answers["new@example.com"]
    assert [a["code"] for a in answers["new@example.com"]] == ["otp_invalid"] * 5 + ["otp_locked"]


def test_guessing_the_unsent_code_reveals_nothing_and_creates_nothing(web, make_user):
    make_user("taken")
    code = otp.issue("taken@example.com")  # stands in for a lucky guess
    response = web("post", "/auth/signup", signup_payload(code, email="taken@example.com"))
    assert (response.status_code, response.json()["code"]) == (400, "otp_invalid")
    assert User.objects.count() == 1


def test_the_code_for_a_registered_email_is_never_sent(web, make_user):
    make_user("taken")
    web("post", "/auth/signup/code", {"email": "taken@example.com"})
    assert len(mail.outbox) == 1
    assert not re.search(r"\b\d{6}\b", mail.outbox[0].body)


def sign_in(web, identifier, password="Str0ng!pass", ip="10.0.0.1"):
    web.client.defaults["REMOTE_ADDR"] = ip
    return web("post", "/auth/session", {"identifier": identifier, "password": password})


@pytest.mark.parametrize("identifier", ["sam", "nobody"], ids=["real account", "unknown account"])
def test_guessing_is_limited_per_account_across_ips(web, make_user, identifier):
    make_user("sam")
    for i in range(10):
        assert sign_in(web, identifier, "wrong-password", ip=f"10.0.0.{i}").status_code == 401

    locked = sign_in(web, identifier, ip="10.9.9.9")  # even the right password, from a fresh address
    assert (locked.status_code, locked.json()["code"]) == (429, "login_locked")
    assert int(locked["Retry-After"]) > 0


def test_username_is_case_insensitive_and_shares_one_budget(web, make_user):
    make_user("sam")
    assert sign_in(web, "SAM").json()["username"] == "sam"
    for i in range(10):
        sign_in(web, ["sam", "Sam", "SAM"][i % 3], "wrong-password")
    assert sign_in(web, "sAm").status_code == 429


def test_username_and_email_share_one_budget(web, make_user):
    make_user("sam")
    for i in range(10):
        sign_in(web, "sam" if i % 2 else "SAM@example.com", "wrong-password")
    assert sign_in(web, "sam@example.com").status_code == 429
    assert sign_in(web, "sam").status_code == 429


def test_a_successful_sign_in_resets_the_count(web, make_user):
    make_user("sam")
    for _ in range(2):
        for _ in range(9):
            sign_in(web, "sam", "wrong-password")
        assert sign_in(web, "sam").status_code == 200


def test_django_admin_login_is_limited_too(client, make_user):
    make_user("root", is_staff=True, is_superuser=True)

    def attempt(password):
        return client.post("/admin/login/?next=/admin/", {"username": "root", "password": password})

    for _ in range(10):
        attempt("wrong-password")
    assert attempt("Str0ng!pass").status_code == 200  # the form again, not a redirect into the admin
    assert "_auth_user_id" not in client.session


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
