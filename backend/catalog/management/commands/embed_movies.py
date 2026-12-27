"""Turn on search by meaning: download the model (once, about 220 MB) and index the movies.

    python manage.py embed_movies

Safe to run again: only new or changed movies are processed. New movies are indexed
automatically afterwards.
"""

from django.core.management.base import BaseCommand, CommandError

from catalog import embeddings
from catalog.models import Movie


class Command(BaseCommand):
    help = "Download the search model if needed and index all movies."

    def add_arguments(self, parser):
        parser.add_argument("--download-only", action="store_true", help="Fetch the model without using the database.")

    def handle(self, *args, download_only, **options):
        embeddings.download()
        if download_only:
            return
        if not embeddings.is_available():
            raise CommandError("Search by meaning is off. Set SEARCH_EMBEDDINGS=true and try again.")
        count = embeddings.index(Movie.objects.prefetch_related("genres"))
        self.stdout.write(self.style.SUCCESS(f"Indexed {count} new or changed movie(s)."))
