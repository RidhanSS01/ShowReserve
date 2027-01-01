"""Counters for abuse limits (seat hoarding, password guessing).

State lives in the Django cache, so production needs a shared one (Redis).
"""

import hashlib
import math
import time

from django.core.cache import cache


def _key(name: str, subject) -> str:
    # Hashed because the subject may be raw user input.
    return f"limit:{name}:{hashlib.sha256(str(subject).encode()).hexdigest()}"


def hit(name: str, subject, window: int) -> int:
    """Count one event and return the total in the current window.

    The increment is atomic, so parallel requests can never read the same total.
    """
    key = _key(name, subject)
    cache.add(key, 0, window)
    count = cache.incr(key)
    if count == 1:
        cache.touch(key, window)
        cache.set(f"{key}:until", time.time() + window, window)
    return count


def retry_after(name: str, subject, window: int) -> int:
    """Seconds until the current window closes."""
    until = cache.get(f"{_key(name, subject)}:until")
    return max(1, math.ceil(until - time.time())) if until else window


def forgive(name: str, subject) -> None:
    """Take back one counted event."""
    try:
        cache.decr(_key(name, subject))
    except ValueError:  # the window already closed
        pass


def reset(name: str, subject) -> None:
    key = _key(name, subject)
    cache.delete_many([key, f"{key}:until"])
