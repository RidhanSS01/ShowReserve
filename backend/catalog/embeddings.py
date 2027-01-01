"""Search by meaning: turns text into vectors with a small model that runs on this machine.

"stuck in a time loop" finds "relives the same Tuesday" although they share no words.

This is an extra, never a requirement. If the model isn't downloaded or fails, every
function here returns nothing and search falls back to keywords. The model is only ever
downloaded by `manage.py embed_movies`, never while someone waits for a page.
"""

import hashlib
import logging
from collections.abc import Iterable
from functools import lru_cache

from django.conf import settings
from django.db import connection
from pgvector.django import CosineDistance

from .models import Movie, MovieEmbedding

logger = logging.getLogger(__name__)

# Chosen on the dev queries, see docs/SEARCH_EVALUATION.md. Another model needs new vectors
# (run embed_movies), new thresholds in services.py, and a migration if its size differs.
MODEL = "BAAI/bge-base-en-v1.5"
_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "  # how this model was trained


def _load(*, download: bool):
    from fastembed import TextEmbedding  # slow import, so only when needed

    return TextEmbedding(
        MODEL, cache_dir=str(settings.EMBEDDING_CACHE_DIR), threads=2, local_files_only=not download
    )


def download() -> None:
    _load(download=True)
    _model.cache_clear()


@lru_cache(maxsize=1)
def _model():
    """The loaded model, or None. Loaded once per process, on first use."""
    if not settings.SEARCH_EMBEDDINGS:
        return None
    try:
        return _load(download=False)
    except Exception as exc:  # a missing or broken model must not break search
        logger.warning("search.embeddings_unavailable (run `manage.py embed_movies`): %s", exc)
        return None


def is_available() -> bool:
    return _model() is not None


def encode(texts: list[str]) -> list[list[float]] | None:
    model = _model()
    if model is None:
        return None
    try:
        return [vector.tolist() for vector in model.embed(texts)]
    except Exception:
        logger.exception("search.embedding_failed")
        return None


def index(movies: Iterable[Movie]) -> int:
    """Store vectors for the movies that are new or whose text changed. Returns how many."""
    texts = {
        m.pk: f"{m.title}. {', '.join(sorted(g.name for g in m.genres.all()))}. {m.description}" for m in movies
    }
    hashes = {pk: hashlib.sha256(f"{MODEL}\n{text}".encode()).hexdigest() for pk, text in texts.items()}
    current = dict(MovieEmbedding.objects.filter(pk__in=texts).values_list("pk", "text_hash"))
    stale = [pk for pk in texts if current.get(pk) != hashes[pk]]
    vectors = encode([texts[pk] for pk in stale]) if stale else []
    if vectors is None:
        return 0
    MovieEmbedding.objects.bulk_create(
        [MovieEmbedding(movie_id=pk, vector=v, model=MODEL, text_hash=hashes[pk])
         for pk, v in zip(stale, vectors, strict=True)],
        update_conflicts=True, unique_fields=["movie"], update_fields=["vector", "model", "text_hash"],
    )
    return len(stale)


def similarity(query: str, movie_ids: Iterable[int]) -> dict[int, float]:
    """Cosine similarity of the query to each movie that has a vector (1 = same meaning)."""
    vectors = encode([_QUERY_PREFIX + query])
    if not vectors:
        return {}
    rows = MovieEmbedding.objects.filter(movie_id__in=movie_ids, model=MODEL)
    if connection.vendor == "postgresql":
        # Exact, not approximate: scanning a few thousand vectors takes milliseconds, and an
        # approximate index could drop films that pass the strict filters.
        distances = rows.annotate(distance=CosineDistance("vector", vectors[0])).values_list("movie_id", "distance")
        return {pk: 1 - distance for pk, distance in distances}
    # SQLite (development): the model returns unit vectors, so the dot product is the cosine.
    return {
        pk: float(sum(a * b for a, b in zip(vector, vectors[0], strict=True)))
        for pk, vector in rows.values_list("movie_id", "vector")
    }
