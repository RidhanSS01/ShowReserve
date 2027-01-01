"""Housekeeping: forget idempotency keys that are too old for anyone to still be retrying."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import IdempotencyKey


class Command(BaseCommand):
    help = "Delete idempotency keys older than a day."

    def handle(self, *args, **options):
        deleted, _ = IdempotencyKey.objects.filter(created_at__lt=timezone.now() - timedelta(days=1)).delete()
        self.stdout.write(f"Deleted {deleted} old idempotency key(s).")
