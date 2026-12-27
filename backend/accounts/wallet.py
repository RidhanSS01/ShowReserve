"""Coin wallet: the only code allowed to change User.balance.

Design:
* Every balance change and its WalletTransaction row are written in the same
  database transaction, so balance == sum(ledger) always holds. Verify it with
  `python manage.py check_wallet_ledger`.
* Debits are a single conditional UPDATE:
      UPDATE user SET balance = balance - :amt WHERE id = :id AND balance >= :amt
  The database evaluates the condition and the write atomically, so two
  concurrent payments can never both pass the balance check (no read-then-write
  race, no overdraft). 0 rows updated means insufficient funds.
"""

import logging
import math

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from showreserve.errors import Conflict, NotFound, PaymentRequired, TooManyRequests

from .models import User, WalletTransaction

logger = logging.getLogger(__name__)
Kind = WalletTransaction.Kind


def _apply(user_id, amount: int, kind: str, reference: str) -> WalletTransaction:
    if amount == 0:
        raise ValueError("amount must be non-zero")
    with transaction.atomic():
        rows = User.objects.filter(pk=user_id)
        if amount < 0:
            rows = rows.filter(balance__gte=-amount)
        if rows.update(balance=F("balance") + amount) == 0:
            if not User.objects.filter(pk=user_id).exists():
                raise NotFound("User not found.")
            raise PaymentRequired("Insufficient balance for this booking.")
        # The UPDATE above holds the row lock until commit, so this read is exact.
        balance_after = User.objects.values_list("balance", flat=True).get(pk=user_id)
        entry = WalletTransaction.objects.create(
            user_id=user_id, kind=kind, amount=amount, balance_after=balance_after, reference=reference
        )
    logger.info("wallet.%s user=%s amount=%+d balance=%d ref=%s", kind, user_id, amount, balance_after, reference)
    return entry


def credit(user_id, amount: int, kind: str, reference: str = "") -> WalletTransaction:
    if amount <= 0:
        raise ValueError("credit amount must be positive")
    return _apply(user_id, amount, kind, reference)


def debit(user_id, amount: int, kind: str, reference: str = "") -> WalletTransaction:
    if amount <= 0:
        raise ValueError("debit amount must be positive")
    return _apply(user_id, -amount, kind, reference)


def top_up(user: User) -> int:
    """Refill the wallet back to TOP_UP_TARGET_COINS, at most once per cooldown window."""
    target = settings.TOP_UP_TARGET_COINS
    cooldown = settings.TOP_UP_COOLDOWN_SECONDS
    with transaction.atomic():
        # Lock the user row so two simultaneous top-up clicks are serialised and
        # the cooldown check cannot be raced.
        locked = User.objects.select_for_update().only("id", "balance").get(pk=user.pk)
        last = (
            WalletTransaction.objects.filter(user_id=locked.pk, kind=Kind.TOP_UP)
            .values_list("created_at", flat=True)
            .first()
        )
        if last is not None:
            elapsed = (timezone.now() - last).total_seconds()
            if elapsed < cooldown:
                wait = int(cooldown - elapsed)
                raise TooManyRequests(
                    f"You can top up again in {math.ceil(wait / 60)} min.", retry_after=wait
                )
        missing = target - locked.balance
        if missing <= 0:
            raise Conflict(f"Your balance is already {locked.balance} coins.", code="balance_full")
        credit(locked.pk, missing, Kind.TOP_UP)
    return target
