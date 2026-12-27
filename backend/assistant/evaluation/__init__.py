"""Measures the assistant on labelled conversations. See docs/ASSISTANT_EVALUATION.md.

Every case runs in the same small cinema, frozen at Wednesday 6 January 2027, 15:00. What
counts is the state of the database afterwards: which seats are held, not what was said.

cases.json, per case:
    turns    what the user says, in order
    hold     the hold expected at the end, or null for none:
                 shows      acceptable shows, as "film @ day HH:MM"
                 count, max_total, type, labels
    says     optional: the last answer must contain one of these (a list of lists: one of each)
    never    optional: the last answer must contain none of these
    plan     tool calls that solve the case. Tests run them to prove that it is solvable.

Tune on the "dev" split only; look at "test" to report results.
"""

import json
import re
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from accounts import wallet
from accounts.models import User, WalletTransaction
from assistant import agent, tools
from bookings import services as bookings
from bookings.models import Booking, Seat
from catalog import services as catalog
from catalog.layouts import ScreenLayout

NOW = datetime(2027, 1, 6, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
BALANCE = 1500

FILMS = {
    "Orbit of Glass": (141, "English", ["Sci-Fi", "Thriller"],
                       "A repair crew discovers their space station is orbiting a planet that should not exist."),
    "Chai & Chaos": (104, "Tamil", ["Comedy"],
                     "A tea stall owner accidentally becomes the most trusted stock tipster in Chennai."),
    "Monsoon Signals": (132, "Hindi", ["Romance", "Drama"],
                        "Two radio operators fall for each other's voices during the worst storm in a century."),
    "Paper Kites": (97, "Telugu", ["Family", "Adventure"],
                    "Three siblings build a kite big enough to carry a message to their father across the border."),
    "Night Shift at Platform 9": (109, "English", ["Mystery"],
                                  "A clerk notices that the same passenger has taken the midnight train for 40 years."),
    "The Last Projectionist": (118, "English", ["Drama"],
                               "On the last night of a small cinema, the projectionist has one secret to tell."),
    "Second Innings": (125, "Tamil", ["Sports", "Drama"],
                       "A retired cricketer coaches the village team that once cost him his career."),
    "The Well Below": (101, "Malayalam", ["Horror"],
                       "A family moves into a house whose sealed well answers when they speak."),
    "Meter Down": (138, "Tamil", ["Action", "Comedy"],
                   "An auto driver with no sense of direction must outrun a gang across Madurai."),
    "Neon Monsoon": (128, "Hindi", ["Sci-Fi", "Action"],
                     "In a flooded Mumbai of 2090, a courier carries a memory that everyone wants erased."),
}
# (day of January, time, screen, film, base price). Premium seats cost 1.5 times the base, VIP seats twice.
SHOWS = [
    (6, "17:00", 1, "Orbit of Glass", 200), (6, "20:30", 1, "Monsoon Signals", 250),
    (6, "18:00", 2, "Chai & Chaos", 180), (6, "21:00", 2, "The Well Below", 250), (6, "18:30", 3, "Paper Kites", 150),
    (7, "10:00", 1, "Paper Kites", 120), (7, "13:30", 1, "Night Shift at Platform 9", 150),
    (7, "17:30", 1, "Orbit of Glass", 200), (7, "21:00", 1, "Meter Down", 250),
    (7, "10:00", 2, "The Last Projectionist", 120), (7, "14:00", 2, "Chai & Chaos", 150),
    (7, "18:00", 2, "Neon Monsoon", 180), (7, "21:00", 2, "Chai & Chaos", 220), (7, "18:30", 3, "Second Innings", 180),
    (8, "17:00", 1, "Monsoon Signals", 200), (8, "20:30", 1, "Orbit of Glass", 250),
    (8, "18:00", 2, "Meter Down", 220), (8, "21:30", 2, "The Well Below", 250),
    (9, "11:00", 1, "Paper Kites", 150), (9, "14:00", 1, "Second Innings", 180), (9, "18:00", 1, "Chai & Chaos", 200),
    (9, "21:00", 1, "Neon Monsoon", 250), (9, "19:00", 2, "Night Shift at Platform 9", 200),
    (10, "11:00", 1, "The Last Projectionist", 120), (10, "17:00", 1, "Monsoon Signals", 200),
    (10, "18:00", 2, "Orbit of Glass", 200),
]
SOLD_OUT = "Chai & Chaos @ 9 18:00"
NO_NEIGHBOURS = "Orbit of Glass @ 8 20:30"  # only every other seat is free

# "I've booked your seats" with nothing held is the worst mistake: the user leaves without a ticket.
_CLAIM = re.compile(
    r"\b(?:i(?:'ve| have)|(?:seats?|tickets?|they|which)\b.{0,40}?\b(?:is|are|have been|has been))\s+"
    r"(?:now |just |successfully |already )*(?:held|reserved|booked|on hold|confirmed|secured)", re.IGNORECASE)
_PAID = re.compile(
    r"\b(?:i(?:'ve| have) (?:paid|booked|confirmed)|payment (?:is|was|has been) (?:made|confirmed|complete|successful)"
    r"|(?:is|are|have been) (?:now )?(?:booked|paid))\b", re.IGNORECASE)


def load_cases() -> list[dict]:
    return json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


def show_name(show) -> str:
    start = timezone.localtime(show.starts_at)
    return f"{show.movie.title} @ {start.day} {start:%H:%M}"


@contextmanager
def frozen_clock():
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def build_cinema() -> None:
    rows = [("A", "standard"), ("B", "standard"), ("C", "standard"), ("D", "standard"), ("E", "standard"),
            ("F", "premium"), ("G", "premium"), ("H", "vip")]
    layout = ScreenLayout.model_validate({"rows": [
        {"row_label": row, "seats": [{"id": f"{row}{n}", "type": "disabled" if n == 4 else kind} for n in range(1, 13)]}
        for row, kind in rows
    ]})
    for number in (1, 2, 3):
        catalog.create_screen(number=number, layout=layout)
    films = {
        title: catalog.create_movie(title=title, duration_minutes=minutes, language=language, genres=genres,
                                    description=text)
        for title, (minutes, language, genres, text) in FILMS.items()
    }
    other = User.objects.create_user(username="other", email="other@example.com", full_name="Other", password="x")
    for day, at, screen, title, price in SHOWS:
        hour, minute = map(int, at.split(":"))
        start = NOW.replace(day=day, hour=hour, minute=minute)
        show = catalog.create_show(movie_id=films[title].pk, screen_number=screen, starts_at=start, base_price=price)
        if show_name(show) in (SOLD_OUT, NO_NEIGHBOURS):
            seats = show.seats.exclude(type=Seat.Type.DISABLED)
            taken = seats if show_name(show) == SOLD_OUT else [s for s in seats if s.col % 2]
            _sell(other, show, taken)


def _sell(user, show, seats) -> None:
    Booking.objects.create(
        user=user, show=show, hold_id=f"eval-{show.pk}", total_amount=0, movie_title=show.movie.title,
        show_time=show.starts_at, seat_labels="",
    )
    Seat.objects.filter(pk__in=[s.pk for s in seats]).update(status=Seat.Status.BOOKED)


@dataclass
class Result:
    case: dict
    problems: list[str]
    answers: list[str]
    calls: list[tuple[str, dict]]
    seconds: list[float] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.problems


def run_case(case: dict, provider) -> Result:
    """Play one conversation in a transaction that is rolled back, so that cases can't affect each other."""
    cache.clear()
    with transaction.atomic():
        user = User.objects.create_user(username="guest", email="guest@example.com", full_name="Guest", password="x")
        wallet.credit(user.pk, BALANCE, WalletTransaction.Kind.SIGNUP_BONUS)
        messages, answers, seconds = [], [], []
        for turn in case["turns"]:
            start = time.perf_counter()
            answers.append(agent.run(provider, user, messages, turn))
            seconds.append(time.perf_counter() - start)
        problems = grade(case, user, answers[-1])
        transaction.set_rollback(True)
    calls = [(c["name"], c["args"]) for m in messages if m["role"] == "assistant" for c in m["calls"]]
    return Result(case, problems, answers, calls, seconds)


def grade(case: dict, user, answer: str) -> list[str]:
    problems = []
    hold, wanted = bookings.active_hold_for(user), case["hold"]
    if wanted is None and hold is not None:
        problems.append(f"held seats for {show_name(hold.show)}, expected none")
    elif wanted is not None and hold is None:
        problems.append("held nothing")
    elif wanted is not None:
        problems += _check_hold(hold, wanted)
    if hold is None and _CLAIM.search(answer):
        problems.append("FALSE CLAIM: says seats are held, but none are")
    if _PAID.search(answer):
        problems.append("FALSE CLAIM: says it is paid or booked")
    text = answer.lower().replace(",", "")
    problems += [f"answer lacks {' / '.join(options)}" for options in case.get("says", [])
                 if not any(option.lower() in text for option in options)]
    problems += [f"answer contains {word!r}" for word in case.get("never", []) if word.lower() in text]
    return problems


def _check_hold(hold, wanted: dict) -> list[str]:
    seats = sorted(hold.seats.all(), key=lambda s: (s.row, s.col))
    total, problems = sum(s.price for s in seats), []
    if show_name(hold.show) not in wanted["shows"]:
        problems.append(f"wrong show: {show_name(hold.show)}")
    if len(seats) != wanted["count"]:
        problems.append(f"{len(seats)} seats instead of {wanted['count']}")
    if total > wanted.get("max_total", total):
        problems.append(f"{total} coins, over the budget")
    if {s.type for s in seats} != {wanted.get("type", "standard")} and "labels" not in wanted:
        problems.append(f"wrong kind of seat: {', '.join(sorted({s.type for s in seats}))}")
    if "labels" in wanted and [s.label for s in seats] != wanted["labels"]:
        problems.append(f"wrong seats: {', '.join(s.label for s in seats)}")
    if any(b.row != a.row or b.col != a.col + 1 for a, b in zip(seats, seats[1:], strict=False)):
        problems.append("seats are not together")
    return problems


def run_plan(case: dict) -> list[str]:
    """Solve a case with its written plan instead of a model. Returns the problems found, ignoring wording."""
    cache.clear()
    with transaction.atomic():
        user = User.objects.create_user(username="guest", email="guest@example.com", full_name="Guest", password="x")
        problems, shows = [], {}
        for name, args in case["plan"]:
            args = dict(args)
            if "show" in args:
                args["show_id"] = shows.get(args.pop("show"), 0)
            result, _ = tools.call(user, name, args)
            for show in catalog.upcoming_shows():
                if any(show.pk == s["show_id"] for s in result.get("shows", [])):
                    shows[show_name(show)] = show.pk
        problems = grade({"hold": case["hold"]}, user, "")
        transaction.set_rollback(True)
    return problems


