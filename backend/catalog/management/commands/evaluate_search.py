"""Score the movie search against the labelled query set.

    python manage.py evaluate_search
    python manage.py evaluate_search --failures 10
    python manage.py evaluate_search --keywords-only

Runs in a temporary database, so your own data is neither used nor changed.
"""

import logging

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from catalog import embeddings, evaluation, services


def load_films() -> None:
    for film in evaluation.load_films():
        services.create_movie(**film)


def current_search(query: str) -> list[str]:
    return [movie.title for movie in services.search_movies(query)]


class Command(BaseCommand):
    help = "Measure search quality (recall@5, nDCG@10) and latency on the labelled query set."

    def add_arguments(self, parser):
        parser.add_argument("--failures", type=int, default=0, metavar="N", help="Also list the N worst dev queries.")

        parser.add_argument("--keywords-only", action="store_true", help="Score without search by meaning.")

    def handle(self, *args, failures, keywords_only, **options):
        if keywords_only:
            settings.SEARCH_EMBEDDINGS = False
        self.stdout.write(f"Search by meaning: {'on' if embeddings.is_available() else 'OFF'}\n\n")
        logging.getLogger("catalog").setLevel(logging.WARNING)
        original = connection.settings_dict["NAME"]
        connection.creation.create_test_db(verbosity=0, autoclobber=True, serialize=False)
        try:
            load_films()
            current_search("warm up")
            results = evaluation.run(current_search)
        finally:
            connection.creation.destroy_test_db(original, verbosity=0)

        self.stdout.write("| | queries | recall@5 | nDCG@10 | empty |\n|---|---|---|---|---|")
        for split in ("dev", "test", "fresh"):
            self.row(f"**{split}**", [r for r in results if r.split == split])
        for category in dict.fromkeys(r.category for r in results if r.relevant):
            self.row(category, [r for r in results if r.category == category])
        overall = evaluation.summarise(results)
        self.stdout.write(
            f"\nNothing to find, and nothing returned: {overall['correctly_empty']:.0%}"
            f"\nLatency: p50 {overall['p50_ms']:.1f} ms, p95 {overall['p95_ms']:.1f} ms"
        )

        # Only dev: reading test failures and then fixing them would make the test score meaningless.
        dev = [r for r in results if r.split == "dev" and r.relevant]
        for r in sorted(dev, key=lambda r: evaluation.ndcg_at(10, r.ranked, r.relevant))[:failures]:
            self.stdout.write(f"\n[{r.category}] {r.query}")
            self.stdout.write(f"  got:    {r.ranked[:5]}\n  wanted: {sorted(r.relevant)[:5]}")

    def row(self, name, results):
        answerable = [r for r in results if r.relevant]
        s = evaluation.summarise(answerable)
        scores = f"{s['recall@5']:.2f} | {s['ndcg@10']:.2f} | {s['empty']:.0%}"
        self.stdout.write(f"| {name} | {len(answerable)} | {scores} |")
