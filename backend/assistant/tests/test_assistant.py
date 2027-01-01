"""The assistant with a scripted model: what it may do, and what happens when the model misbehaves."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import WalletTransaction
from assistant import agent, api, tools
from assistant.providers import Ollama, Reply
from bookings import services as bookings
from bookings.models import Booking, SeatHold
from catalog import services as catalog
from showreserve.errors import DomainError, ServiceUnavailable

pytestmark = pytest.mark.django_db


class Scripted:
    """A stand-in model: plays back tool calls and answers in order."""

    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def reply(self, system, messages, definitions, timeout):
        self.seen.append(list(messages))
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            return Reply(step)
        return Reply("", [{"id": str(i), "name": name, "args": args} for i, (name, args) in enumerate(step)])


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def web(client, user, monkeypatch):
    client.force_login(user)

    def use(*steps):
        model = Scripted(*steps)
        monkeypatch.setattr(api, "get_provider", lambda: model)
        return model

    client.use = use
    client.say = lambda text: client.post("/api/v1/assistant", {"text": text}, content_type="application/json")
    return client


def hold(user, show, **args):
    return tools.call(user, "hold_seats", {"show_id": show.pk, **args})


def test_it_holds_seats_but_never_pays(web, user, show):
    web.use([("find_shows", {"query": "space"})], [("hold_seats", {"show_id": show.pk, "count": 2})], "Held A2 and A3.")
    body = web.say("2 seats for the space film").json()
    assert [m["role"] for m in body["messages"]] == ["user", "assistant"]
    assert body["hold"]["total_price"] == 200
    user.refresh_from_db()
    assert user.balance == 1500
    assert not Booking.objects.exists()


def test_no_tool_can_pay_or_cancel_a_booking():
    assert set(tools.TOOLS) == {"find_shows", "hold_seats", "release_hold", "my_account"}


def test_the_page_gets_the_real_hold_even_if_the_model_lies(web):
    web.use("I've booked 5 VIP seats for you!")
    assert web.say("book something").json()["hold"] is None


def test_the_conversation_continues_and_can_be_cleared(web):
    model = web.use("How many seats?", "OK, one.")
    web.say("a comedy please")
    web.say("just one")
    assert [m.get("text") for m in model.seen[1]] == ["a comedy please", "How many seats?", "just one"]
    assert len(web.get("/api/v1/assistant").json()["messages"]) == 4
    assert web.delete("/api/v1/assistant").status_code == 204
    assert web.get("/api/v1/assistant").json()["messages"] == []


def test_a_failed_answer_is_not_remembered_and_does_not_block_the_next(web):
    web.use(ServiceUnavailable("down"), "Hello!")
    assert web.say("hi").status_code == 503
    assert [m["text"] for m in web.say("hi").json()["messages"]] == ["hi", "Hello!"]


def test_bold_marks_are_removed(web):
    web.use("**Orbit of Glass** is on at 17:00.")
    assert web.say("what's on?").json()["messages"][-1]["text"] == "Orbit of Glass is on at 17:00."


def test_it_is_off_by_default(web):
    assert web.get("/api/v1/assistant").json()["enabled"] is False
    assert web.say("hi").json()["code"] == "assistant_off"


def test_it_needs_a_signed_in_user(client):
    assert client.get("/api/v1/assistant").status_code == 401


@pytest.mark.parametrize("text", ["", "   ", "x" * 501])
def test_bad_messages_are_refused(web, text):
    web.use("unused")
    assert web.say(text).status_code == 422


def test_a_long_chat_is_stopped(web, monkeypatch):
    monkeypatch.setattr(api, "MAX_TURNS", 1)
    web.use("Hi!")
    web.say("hi")
    assert web.say("again").json()["code"] == "chat_full"


def test_a_model_that_never_answers_is_stopped(user):
    model = Scripted(*[[("my_account", {})]] * 20)
    messages = []
    assert agent.run(model, user, messages, "hi") == agent.GAVE_UP
    assert len(model.seen) == agent.MAX_ROUNDS
    assert messages[-1]["text"] == agent.GAVE_UP


@pytest.mark.parametrize(("name", "args"), [
    ("pay", {}), ("hold_seats", {}), ("hold_seats", {"show_id": "abc", "count": 2}),
    ("hold_seats", {"show_id": 999, "count": 1}), ("hold_seats", {"show_id": 1, "count": 11}),
    ("find_shows", {"day": "someday"}), ("find_shows", {"day": "2001-01-01"}), ("release_hold", {}),
])
def test_wrong_tool_calls_are_explained_to_the_model(user, name, args):
    result, failed = tools.call(user, name, args)
    assert failed and result["error"]


def test_blank_arguments_from_small_models_are_ignored(user, show):
    result, failed = tools.call(user, "find_shows", {"query": None, "day": "null", "part_of_day": ""})
    assert not failed and len(result["shows"]) == 1


def test_the_budget_is_enforced_by_code(user, show):
    result, failed = hold(user, show, count=3, max_total=250)
    assert failed and "300" in result["error"]
    assert not SeatHold.objects.exists()


def test_seats_are_together_unless_the_user_agrees_otherwise(user, make_user, show, seat):
    bookings.hold_seats(make_user("bob"), show.pk, [seat("A2")])
    assert hold(user, show, count=3)[1]  # A1, A3 and A4 are free
    assert hold(user, show, count=2)[0]["held"] == ["A3", "A4"]
    assert sorted(hold(user, show, count=3, allow_apart=True)[0]["held"]) == ["A1", "A3", "A4"]


def test_named_seats_are_all_or_nothing(user, show):
    assert hold(user, show, count=2, seat_labels=["a1", "A2"])[0]["held"] == ["A1", "A2"]
    result, failed = hold(user, show, count=2, seat_labels=["A3", "B2"])  # B2 is not a seat
    assert failed and "B2" in result["error"]
    assert [s.label for s in bookings.active_hold_for(user).seats.all()] == ["A1", "A2"]


def test_changing_a_hold_swaps_it_and_a_failed_change_keeps_it(user, make_user, show):
    hold(user, show, count=2)
    result, _ = hold(user, show, count=4)  # needs the two seats already held
    assert result["held"] == ["A1", "A2", "A3", "A4"] and "replaced" in result
    assert hold(user, show, count=5)[1]
    assert bookings.active_hold_for(user).seats.count() == 4
    assert SeatHold.objects.count() == 1


def test_the_model_cannot_drop_a_wish_without_asking(user, show):
    rules = tools.TurnRules()
    args = {"show_id": show.pk, "count": 3}
    assert "budget" in rules.call(user, "hold_seats", args | {"max_total": 100})[0]["error"]
    assert "Already refused" in rules.call(user, "hold_seats", args)[0]["error"]
    assert not tools.TurnRules().call(user, "hold_seats", args)[1]  # fine once the user has spoken again


def test_the_model_cannot_release_what_it_just_held(user, show):
    rules = tools.TurnRules()
    rules.call(user, "hold_seats", {"show_id": show.pk, "count": 1})
    assert rules.call(user, "release_hold", {})[1]
    assert not tools.TurnRules().call(user, "release_hold", {})[1]


def test_other_times_are_offered_when_nothing_fits(user, show):
    result, _ = tools.call(user, "find_shows", {"day": "today", "seats_wanted": 2})
    assert "2 seats" in result["note"]
    assert result["shows"] == [] and result["other_times"][0]["film"] == "Orbit of Glass"


def test_my_account_shows_only_your_own_data(user, make_user, show):
    bob = make_user("bob", coins=700)
    hold(user, show, count=1)
    bookings.confirm_hold(user, bookings.active_hold_for(user).pk)
    mine, theirs = tools.call(user, "my_account", {})[0], tools.call(bob, "my_account", {})[0]
    assert (mine["balance_coins"], len(mine["bookings"])) == (1400, 1)
    assert theirs == {"balance_coins": 700, "holding": None, "bookings": []}
    assert WalletTransaction.objects.filter(user=bob).count() == 1


@pytest.mark.parametrize(("text", "first", "last"), [
    ("today", 0, 0), ("Tomorrow", 1, 1), ("wednesday", 0, 0), ("friday", 2, 2), ("this weekend", 3, 4),
    ("week", 0, 6), ("2027-01-09", 3, 3),
])
def test_days(monkeypatch, text, first, last):
    wednesday = timezone.make_aware(timezone.datetime(2027, 1, 6, 15))
    monkeypatch.setattr("django.utils.timezone.now", lambda: wednesday)
    today = wednesday.date()
    assert tools._days(text) == (today + timedelta(days=first), today + timedelta(days=last))


def test_a_started_show_cannot_be_held(user, show):
    catalog.Show.objects.filter(pk=show.pk).update(starts_at=timezone.now() - timedelta(minutes=1))
    assert hold(user, show, count=1)[1]


def test_an_unreachable_model_is_a_clean_error(settings):
    settings.ASSISTANT_OLLAMA_URL = "http://127.0.0.1:9"
    with pytest.raises(DomainError) as error:
        Ollama().reply("system", [{"role": "user", "text": "hi"}], tools.definitions(), 2)
    assert error.value.status == 503
