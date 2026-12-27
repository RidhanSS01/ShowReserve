"""Housekeeping for expired seat holds.

Correctness doesn't depend on this (expired holds are reclaimed lazily when
someone books), but it keeps the table small. Run it from any scheduler:
cron, a Kubernetes CronJob, or the `hold-reaper` service in docker-compose.yml.
"""

from django.core.management.base import BaseCommand

from bookings.services import release_expired_holds


class Command(BaseCommand):
    help = "Release seats held by expired holds."

    def handle(self, *args, **options):
        released = release_expired_holds()
        self.stdout.write(f"Released {released} expired hold(s).")
