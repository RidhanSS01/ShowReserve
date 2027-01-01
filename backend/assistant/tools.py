"""What the assistant can do. There is deliberately no tool that pays or cancels a booking.

The model only has to understand the request. Anything that must be exact is done here:
resolving "saturday", choosing seats that are together, keeping to the budget. The user
comes from the session, never from the model.
"""

import re
from collections import defaultdict
from datetime import date, time, timedelta
from typing import Literal

from django.db.models import Prefetch
from django.utils import timezone
from pydantic import BaseModel, Field, ValidationError, model_validator

from bookings import services as bookings
from bookings.models import Booking, Seat
from catalog import services as catalog
from showreserve.errors import DomainError

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PARTS_OF_DAY = {  # overlapping on purpose: a film at 21:00 is "tonight" as well as "this evening"
    "morning": (time(0), time(12)),
    "afternoon": (time(12), time(17)),
    "evening": (time(17), time.max),
    "night": (time(18), time.max),
}
MAX_SHOWS = 12


class Args(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def drop_blanks(cls, values):
        """Small models fill unused fields with null, "none" or ""."""
        blank = (None, "", "null", "none", "None", "any")
        return {k: v for k, v in values.items() if not (isinstance(v, str | None) and v in blank)}


class FindShows(Args):
    """Find upcoming shows, with prices and free seats. Call this before answering anything about films or times."""

    query: str = Field("", max_length=200, description=(
        "The film wanted, in the user's words: a title, genre, language, mood or length. "
        "Leave out the day, time, number of seats and budget. Empty means every film."
    ))
    day: str = Field("", description=(
        "today, tomorrow, weekend, a weekday, YYYY-MM-DD, or week (the next 7 days). Empty: any day. "
        "Vague words such as 'soon' or 'the next few days' mean week."
    ))
    part_of_day: Literal["", "morning", "afternoon", "evening", "night"] = ""
    # Not used to search: small models lose track of the number once they have read the results.
    seats_wanted: int = Field(0, ge=0, description="How many seats the user said they want. 0 if they didn't say.")


class HoldSeats(Args):
    """Hold seats for one show. Only call this once the user has said how many seats they want.
    Seats next to each other are chosen automatically, cheapest first. A new hold replaces the user's current one."""

    show_id: int = Field(description="From find_shows")
    count: int = Field(ge=1, le=10, description="How many seats the user asked for. Never guess.")
    seat_type: Literal["", "standard", "premium", "vip"] = Field("", description="Only if the user asked for one")
    max_total: int = Field(0, ge=0, description="The user's budget in coins for all seats together. 0: none given")
    seat_labels: list[str] = Field([], max_length=10, description="Only if the user named seats, such as E3")
    allow_apart: bool = Field(False, description="True only if the user agreed to sit apart")


class ReleaseHold(Args):
    """Give up the seats the user is holding. Only when the user asks for that."""


class MyAccount(Args):
    """The user's coin balance, current hold and upcoming bookings."""


def _days(text: str) -> tuple[date, date] | None:
    """The first and last day meant by "today", "saturday", "weekend" or a date."""
    text, today = text.strip().lower().removeprefix("this ").removeprefix("on "), timezone.localdate()
    if not text:
        return None
    if text in ("today", "tonight"):
        return today, today
    if text == "tomorrow":
        return today + timedelta(days=1), today + timedelta(days=1)
    if text in ("week", "next 7 days"):
        return today, today + timedelta(days=6)
    if text == "weekend":
        saturday = today + timedelta(days=(5 - today.weekday()) % 7)
        return (today, today) if today.weekday() == 6 else (saturday, saturday + timedelta(days=1))
    if text.removeprefix("next ") in WEEKDAYS:
        day = today + timedelta(days=(WEEKDAYS.index(text.removeprefix("next ")) - today.weekday()) % 7)
        return day, day
    try:
        return date.fromisoformat(text), date.fromisoformat(text)
    except ValueError:
        raise DomainError(f"Unknown day {text!r}. Use today, tomorrow, week, a weekday or YYYY-MM-DD.") from None


def _when(moment) -> str:
    return f"{timezone.localtime(moment):%a %d %b, %H:%M}"


def _describe(show) -> dict:
    seats = defaultdict(lambda: [0, 0])
    for seat in show.seats.all():
        seats[seat.type][0] = seat.price
        seats[seat.type][1] += bookings.effective_status(seat) == Seat.Status.AVAILABLE
    return {
        "show_id": show.pk,
        "film": show.movie.title,
        "when": _when(show.starts_at),
        "language": show.movie.language.name,
        "genres": [g.name for g in show.movie.genres.all()],
        "minutes": show.movie.duration_minutes,
        "seats": {kind: f"{price} coins each, {left} left" for kind, (price, left) in seats.items()}
        if any(left for _, left in seats.values()) else "SOLD OUT",
    }


def find_shows(user, args: FindShows) -> dict:
    days = _days(args.day)
    if days and days[1] < timezone.localdate():
        raise DomainError("That day is in the past.")
    shows = catalog.upcoming_shows().order_by("starts_at").prefetch_related(
        "movie__genres", Prefetch("seats", Seat.objects.exclude(type=Seat.Type.DISABLED)),
    )
    if args.query:
        films = [movie.pk for movie in catalog.search_movies(args.query)]
        if not films:
            return {"shows": [], "note": "No film matches. Say so; don't offer something else as if it did."}
        # Best matches first, but only the few that matter: search also returns loosely related films.
        shows = shows.filter(movie__in=films)

    def fits(show):
        start = timezone.localtime(show.starts_at)
        first, last = PARTS_OF_DAY.get(args.part_of_day, (time.min, time.max))
        return (not days or days[0] <= start.date() <= days[1]) and first <= start.time() < last

    found = list(shows)
    matching = [show for show in found if fits(show)]
    if matching:
        result = {
            "shows": [_describe(show) for show in matching[:MAX_SHOWS]],
            "next": f"The user wants {args.seats_wanted} seats: choose the show that fits best and call hold_seats "
                    "now, without asking first." if args.seats_wanted
            else "The user hasn't said how many seats. If they asked a question, answer it. If they want to book, "
                 "ask how many. Don't hold any yet.",
        }
        if len(matching) > MAX_SHOWS:
            result["note"] = f"{len(matching) - MAX_SHOWS} more. Ask for a day or a kind of film to narrow it down."
        return result
    return {
        "shows": [],
        "note": "Nothing at that time. Tell the user, and offer these other times. Don't hold them without asking."
                + (f" They want {args.seats_wanted} seats, so don't ask how many. Once they pick one of these, "
                   "call hold_seats with its show_id." if args.seats_wanted else ""),
        "other_times": [_describe(show) for show in found[:5]],
    }


def _choose(seats: list[Seat], args: HoldSeats) -> list[Seat]:
    """The cheapest seats next to each other; among those, the most central ones furthest from the screen."""
    if args.seat_type:
        seats = [s for s in seats if s.type == args.seat_type]
    if len(seats) < args.count:
        raise DomainError(f"Only {len(seats)} {args.seat_type} seats are left.".replace("  ", " "))
    middle = (min(s.col for s in seats) + max(s.col for s in seats)) / 2

    def cost(group):
        return sum(s.price for s in group), sum(abs(s.col - middle) for s in group), [-ord(s.row[-1]) for s in group]

    if args.allow_apart:
        return sorted(seats, key=lambda s: cost([s]))[: args.count]
    places = {(s.row, s.col): s for s in seats}
    groups = [
        group for s in seats
        if None not in (group := [places.get((s.row, s.col + i)) for i in range(args.count)])
    ]
    if not groups:
        raise DomainError(f"There are no {args.count} seats next to each other. Ask if sitting apart is fine.")
    return min(groups, key=cost)


def hold_seats(user, args: HoldSeats) -> dict:
    show = catalog.upcoming_shows().filter(pk=args.show_id).first()
    if show is None:
        raise DomainError("No such show. Use a show_id from find_shows.")
    current = bookings.active_hold_for(user)
    free = [
        seat for seat in show.seats.exclude(type=Seat.Type.DISABLED)
        if bookings.effective_status(seat) == Seat.Status.AVAILABLE or (current and seat.hold_id == current.pk)
    ]
    if args.seat_labels:
        wanted = {re.sub(r"\W", "", label).upper() for label in args.seat_labels}
        chosen = [seat for seat in free if seat.label in wanted]
        if missing := wanted - {seat.label for seat in chosen}:
            raise DomainError(f"Not available: {', '.join(sorted(missing))}. Nothing was held.")
    else:
        chosen = _choose(free, args)
    total = sum(seat.price for seat in chosen)
    if args.max_total and total > args.max_total:
        raise DomainError(f"The cheapest option costs {total} coins, over the budget. Nothing was held.")

    hold = bookings.hold_seats(user, show.pk, [seat.pk for seat in chosen], replace=True)
    result = {
        "held": [seat.label for seat in chosen],
        "film": show.movie.title,
        "when": _when(show.starts_at),
        "total_coins": total,
        "minutes_to_pay": round((hold.expires_at - timezone.now()).total_seconds() / 60),
        "next": "Not booked yet: the user must press the pay button shown below your message. You cannot pay.",
    }
    if current:
        result["replaced"] = f"the earlier hold for {current.show.movie.title}, {_when(current.show.starts_at)}"
    return result


def release_hold(user, args: ReleaseHold) -> dict:
    hold = bookings.active_hold_for(user)
    if hold is None:
        raise DomainError("The user isn't holding any seats.")
    bookings.release_hold(user, hold.pk)
    return {"released": hold.show.movie.title}


def my_account(user, args: MyAccount) -> dict:
    user.refresh_from_db(fields=["balance"])
    hold = bookings.active_hold_for(user)
    upcoming = Booking.objects.filter(
        user=user, status=Booking.Status.CONFIRMED, show_time__gt=timezone.now()
    ).order_by("show_time")[:10]
    return {
        "balance_coins": user.balance,
        "holding": hold and {
            "film": hold.show.movie.title, "when": _when(hold.show.starts_at),
            "seats": [seat.label for seat in hold.seats.all()],
        },
        "bookings": [{"film": b.movie_title, "when": _when(b.show_time), "seats": b.seat_labels} for b in upcoming],
    }


TOOLS = {
    "find_shows": (FindShows, find_shows),
    "hold_seats": (HoldSeats, hold_seats),
    "release_hold": (ReleaseHold, release_hold),
    "my_account": (MyAccount, my_account),
}


def definitions() -> list[dict]:
    out = []
    for name, (args, _) in TOOLS.items():
        schema = args.model_json_schema()
        description = " ".join(schema.pop("description").split())
        out.append({"name": name, "description": description, "parameters": schema})
    return out


def call(user, name: str, raw_args: dict) -> tuple[dict, bool]:
    """Run a tool. Returns (result, failed). Mistakes are reported to the model, so that it can correct itself."""
    if name not in TOOLS:
        return {"error": f"There is no tool {name!r}. Use one of: {', '.join(TOOLS)}."}, True
    schema, function = TOOLS[name]
    try:
        return function(user, schema.model_validate(raw_args)), False
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return {"error": f"Invalid arguments. {problems}"}, True
    except DomainError as exc:
        return {"error": exc.message, "refused": True}, True


class TurnRules:
    """What the model may not do before the user has spoken again. A prompt can only ask for this; code can insist."""

    def __init__(self):
        self.refused_shows: set[str] = set()
        self.has_held = False

    def call(self, user, name: str, args: dict) -> tuple[dict, bool]:
        show_id = str(args.get("show_id"))
        if name == "hold_seats" and show_id in self.refused_shows:
            # Otherwise it drops the wish that was in the way: seats together, or the budget.
            return {"error": "Already refused. Explain the problem to the user and ask what they prefer."}, True
        if name == "release_hold" and self.has_held:
            return {"error": "You have just held these seats for the user. Keep them."}, True
        result, failed = call(user, name, args)
        if name == "hold_seats":
            self.has_held |= not failed
            if result.get("refused"):
                self.refused_shows.add(show_id)
        return result, failed
