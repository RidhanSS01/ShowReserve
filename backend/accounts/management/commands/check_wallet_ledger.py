"""Reconciliation: prove that every balance equals the sum of its ledger.

    python manage.py check_wallet_ledger

Exits non-zero on any mismatch, so it can run as a scheduled job or in CI.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Sum, Value
from django.db.models.functions import Coalesce

from accounts.models import User


class Command(BaseCommand):
    help = "Verify that user balances match the wallet ledger."

    def handle(self, *args, **options):
        users = User.objects.annotate(ledger_total=Coalesce(Sum("wallet_transactions__amount"), Value(0)))
        mismatches = [(u.username, u.balance, u.ledger_total) for u in users if u.balance != u.ledger_total]
        for username, balance, ledger in mismatches:
            self.stderr.write(f"MISMATCH {username}: balance={balance} ledger={ledger}")
        if mismatches:
            raise CommandError(f"{len(mismatches)} wallet(s) out of balance.")
        self.stdout.write(self.style.SUCCESS(f"OK: {users.count()} wallets reconcile with the ledger."))
