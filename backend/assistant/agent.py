"""The loop: ask the model, run the tools it asks for, repeat until it answers."""

import json
import logging
import time

from django.conf import settings
from django.utils import timezone

from showreserve.errors import ServiceUnavailable

from . import tools
from .providers import Provider

logger = logging.getLogger(__name__)

MAX_ROUNDS = 6
GAVE_UP = "Sorry, I couldn't work that out. Try naming the film, the day and how many seats you need."

PROMPT = """You are the booking assistant of ShowReserve, a cinema. Today is {today}.

You help with this cinema's films, show times, seats, holds and the user's account. Politely decline anything else.

- Get every fact from a tool. Never invent films, times, prices or seats.
- If the user said what to see, when, and how many seats, find the show and hold the seats straight away.
- If the number of seats is missing, don't hold anything: say what you found and ask how many. "Me and a friend" is 2.
- If the user is only asking a question, answer it and hold nothing.
- If nothing fits the film, day, seats or budget they asked for, say so and offer the closest option. Don't hold it.
- You can hold seats but never pay. Paying is always the user's own click. Never say seats are booked or paid for.
- To cancel a paid booking, the user opens the "My bookings" page.
- Prices are in coins. Answer in one to three short sentences, without show ids."""


def run(provider: Provider, user, messages: list[dict], text: str) -> str:
    """Answer `text`, appending everything said and done to `messages`."""
    deadline = time.monotonic() + settings.ASSISTANT_TIMEOUT_SECONDS
    system = PROMPT.format(today=f"{timezone.localdate():%A, %d %B %Y}")
    messages.append({"role": "user", "text": text})
    rules = tools.TurnRules()
    for _ in range(MAX_ROUNDS):
        left = deadline - time.monotonic()
        if left <= 0:
            raise ServiceUnavailable("The assistant took too long. Please try again.")
        reply = provider.reply(system, messages, tools.definitions(), left)
        if not reply.calls:
            reply.text = reply.text.replace("**", "").strip() or GAVE_UP  # the page shows plain text
        messages.append(reply.as_message())
        if not reply.calls:
            return reply.text
        for call in reply.calls:
            result, failed = rules.call(user, call["name"], call["args"])
            logger.info("assistant.tool user=%s tool=%s failed=%s", user.pk, call["name"], failed)
            messages.append({
                "role": "tool", "id": call["id"], "name": call["name"],
                "content": json.dumps(result, ensure_ascii=False), "error": failed,
            })
    messages.append({"role": "assistant", "text": GAVE_UP, "calls": [], "raw": None})
    return GAVE_UP
