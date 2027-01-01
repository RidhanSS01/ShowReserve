"""The booking assistant: /api/v1/assistant. One conversation per user, forgotten after half an hour."""

from django.core.cache import cache
from ninja import Router, Status
from ninja.security import django_auth

from bookings.services import active_hold_for
from showreserve.errors import Conflict, DomainError, ServiceUnavailable
from showreserve.throttles import per_user

from . import agent
from .providers import get_provider
from .schemas import ChatOut, MessageIn

router = Router(auth=django_auth)

CHAT_TTL_SECONDS = 30 * 60
MAX_TURNS = 15  # keeps a conversation within the model's memory
LOCK_SECONDS = 120  # longer than any answer; only matters if a worker dies while answering


def _key(user) -> str:
    return f"assistant:chat:{user.pk}"


def _chat(user, messages: list[dict]) -> dict:
    return {
        "enabled": get_provider() is not None,
        "messages": [m for m in messages if m["role"] != "tool" and m["text"]],
        "hold": active_hold_for(user),
    }


@router.get("", response=ChatOut)
def conversation(request):
    return _chat(request.user, cache.get(_key(request.user), []))


@router.post("", response=ChatOut, throttle=per_user("assistant", "10/m", "60/h"))
def send_message(request, payload: MessageIn):
    """Say something and get the whole conversation back, including the answer. It can hold seats, never pay."""
    provider, user, text = get_provider(), request.user, payload.text.strip()
    if provider is None:
        raise ServiceUnavailable("The assistant is switched off.", code="assistant_off")
    if not text:
        raise DomainError("Write a message first.", status=422)
    lock = f"assistant:busy:{user.pk}"
    if not cache.add(lock, True, LOCK_SECONDS):
        raise Conflict("Still answering your last message.", code="assistant_busy")
    try:
        messages = cache.get(_key(user), [])
        if sum(m["role"] == "user" for m in messages) >= MAX_TURNS:
            raise Conflict("This chat is full. Start a new one.", code="chat_full")
        agent.run(provider, user, messages, text)
        # Saved only when it worked: after an error the user can simply send the message again.
        cache.set(_key(user), messages, CHAT_TTL_SECONDS)
        return _chat(user, messages)
    finally:
        cache.delete(lock)


@router.delete("", response={204: None})
def forget(request):
    """Start a new conversation. Seats on hold stay on hold."""
    cache.delete(_key(request.user))
    return Status(204, None)
