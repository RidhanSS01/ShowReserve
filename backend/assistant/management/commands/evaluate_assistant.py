"""Score the booking assistant on the labelled conversations.

    ASSISTANT_PROVIDER=ollama python manage.py evaluate_assistant
    python manage.py evaluate_assistant --split dev --failures

Runs in a temporary database, so your own data is neither used nor changed.
"""

import logging
from statistics import median, quantiles

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.test import override_settings

from assistant import evaluation
from assistant.providers import get_provider


class Command(BaseCommand):
    help = "Measure how often the booking assistant does the right thing."

    def add_arguments(self, parser):
        parser.add_argument("--split", choices=["dev", "test"], help="Default: both.")
        parser.add_argument("--only", nargs="*", metavar="ID", help="Only these cases, e.g. dev-03 dev-04.")
        parser.add_argument("--failures", action="store_true", help="Show what went wrong in failed dev cases.")

    def handle(self, *args, split, only, failures, **options):
        provider = get_provider()
        if provider is None:
            raise CommandError("Set ASSISTANT_PROVIDER first, e.g. ASSISTANT_PROVIDER=ollama.")
        cases = [c for c in evaluation.load_cases() if split in (None, c["split"]) and (not only or c["id"] in only)]
        # The run clears the cache between cases; a private one keeps real rate limits and chats intact.
        private = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
        logging.disable(logging.INFO)
        original = connection.settings_dict["NAME"]
        connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
        try:
            with override_settings(CACHES=private), evaluation.frozen_clock():
                evaluation.build_cinema()
                results = [evaluation.run_case(case, provider) for case in cases]
        finally:
            connection.creation.destroy_test_db(original, verbosity=0)

        self.stdout.write(f"{settings.ASSISTANT_PROVIDER} / {settings.ASSISTANT_MODEL}\n\n")
        self.stdout.write("| | passed | of |\n|---|---|---|")
        for name in ("dev", "test"):
            self.row(f"**{name}**", [r for r in results if r.case["split"] == name])
        for category in dict.fromkeys(c["category"] for c in cases):
            self.row(category, [r for r in results if r.case["category"] == category])
        times = [s for r in results for s in r.seconds]
        false_claims = sum(any("FALSE CLAIM" in p for p in r.problems) for r in results)
        self.stdout.write(f"\nFalse claims about seats or payment: {false_claims}")
        if len(times) > 1:
            self.stdout.write(f"Time per answer: median {median(times):.1f} s, p95 {quantiles(times, n=20)[-1]:.1f} s")
        if failures:  # dev only: tuning on test failures would make the test score meaningless
            for r in results:
                if not r.passed and r.case["split"] == "dev":
                    self.stdout.write(f"\n{r.case['id']} {' > '.join(r.case['turns'])}")
                    self.stdout.write(f"  problem: {'; '.join(r.problems)}")
                    self.stdout.write(f"  calls:   {r.calls}\n  answers: {r.answers}")

    def row(self, name, results):
        if results:
            self.stdout.write(f"| {name} | {sum(r.passed for r in results)} | {len(results)} |")
