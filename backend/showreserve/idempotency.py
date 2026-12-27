"""Safe retries: the Idempotency-Key header.

A client that never got an answer can't tell whether its request worked. If it sent a key,
it can repeat the request with the same key: the action runs once, and every repeat gets
the first response.

The key is inserted in the same transaction as the action, so the two commit or roll back
together. A duplicate that arrives meanwhile waits on the unique index, then replays.
"""

import hashlib
import logging
from collections.abc import Callable

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from ninja import HeaderEx, P, Schema, Status

from accounts.models import IdempotencyKey
from showreserve.errors import Conflict, DomainError

logger = logging.getLogger(__name__)

KeyHeader = HeaderEx[
    str | None,
    P(
        alias="Idempotency-Key",
        pattern=r"^[\x21-\x7e]{1,128}$",
        description="A random value per action, e.g. a UUID. Reuse it only to retry that same action.",
    ),
]


def _fingerprint(request) -> str:
    return hashlib.sha256(f"{request.method} {request.path}\n".encode() + request.body).hexdigest()


def run(request, key: str | None, schema: type[Schema], action: Callable, *, status: int = 200,
        refresh: Callable[[dict], dict] = lambda body: body):
    """Run `action` once per user and key, and return its response.

    `refresh` updates the parts of a replayed response that go stale.

    Only success is remembered. A refused request changed nothing, so retrying it with the
    same key runs it again: top up after "insufficient balance", then retry the payment.
    """
    if key is None:
        return Status(status, action())

    entry = IdempotencyKey(user=request.user, key=key, fingerprint=_fingerprint(request))
    refused = None
    with transaction.atomic():
        try:
            with transaction.atomic():  # savepoint: a unique violation must not poison the outer tx
                entry.save(force_insert=True)
        except IntegrityError:
            return _replay(entry, status, refresh)
        try:
            result = action()
        except DomainError as exc:
            # Raised after the commit: confirming an expired hold frees its seats, then refuses.
            entry.delete()
            refused = exc
        else:
            entry.response = schema.from_orm(result).model_dump()
            entry.save(update_fields=["response"])
    if refused:
        raise refused
    return Status(status, result)


def _replay(entry: IdempotencyKey, status: int, refresh) -> JsonResponse:
    first = IdempotencyKey.objects.filter(user=entry.user, key=entry.key).first()
    if first is None:  # cleaned up a moment ago
        raise Conflict("Please try again.", code="idempotency_key_expired")
    if first.fingerprint != entry.fingerprint:
        raise DomainError(
            "This Idempotency-Key was already used for a different request.",
            code="idempotency_key_reused", status=422,
        )
    logger.info("idempotency.replayed user=%s", entry.user_id)
    return JsonResponse(refresh(first.response), status=status)
