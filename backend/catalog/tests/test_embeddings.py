"""Search by meaning, mostly with a tiny stand-in model so that the tests are fast and exact."""

import pytest
from django.urls import reverse

from catalog import embeddings, evaluation, services
from catalog.management.commands.evaluate_search import current_search, load_films
from catalog.models import Movie, MovieEmbedding

pytestmark = pytest.mark.django_db

TOPICS = [("time loop", "relives"), ("heist", "robbery", "thieves"), ("cooking", "kitchen", "chef")]
NDCG_FLOOR = 0.80  # with the real model, over all queries


def fake_encode(texts):
    """One dimension per topic: texts about the same topic get the same vector."""
    vectors = []
    for text in texts:
        v = [float(any(word in text.lower() for word in topic)) for topic in TOPICS] + [0.0] * 764 + [0.1]
        length = sum(x * x for x in v) ** 0.5
        vectors.append([x / length for x in v])
    return vectors


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setattr(embeddings, "encode", fake_encode)


def add(title, description, language="English", genre="Drama"):
    return services.create_movie(
        title=title, description=description, duration_minutes=100, language=language, genres=[genre]
    )


def titles(query):
    return [m.title for m in services.search_movies(query)]


def test_finds_a_film_that_shares_no_words(model):
    add("Yesterday Again", "She relives the same Tuesday.")
    add("The Last Vault", "Five thieves and a bank.")
    assert titles("stuck in a time loop") == ["Yesterday Again"]


def test_filters_stay_strict(model):
    add("Hindi Heist", "A robbery.", language="Hindi")
    add("Tamil Drama", "A village school.", language="Tamil")
    assert titles("tamil heist") == ["Tamil Drama"]  # the closest in meaning, but in the wrong language


def test_nothing_similar_means_no_results(model):
    add("The Last Vault", "Five thieves and a bank.")
    assert titles("cooking") == []


def test_editing_a_movie_in_the_admin_updates_its_meaning(model, client, make_user):
    movie = add("Untitled", "Five thieves.")
    client.force_login(make_user("root", is_superuser=True, is_staff=True))
    response = client.post(reverse("admin:catalog_movie_change", args=[movie.pk]), {
        "title": "Untitled", "description": "A chef.", "duration_minutes": 100, "language": movie.language_id,
        "genres": [g.pk for g in movie.genres.all()], "poster_url": "",
    })
    assert response.status_code == 302
    assert titles("cooking") == ["Untitled"]
    assert titles("heist") == []


def test_only_changed_movies_are_reindexed(model):
    movies = [add("A", "Five thieves."), add("B", "A chef.")]
    assert embeddings.index(movies) == 0
    movies[0].description = "A robbery."
    assert embeddings.index(movies) == 1


def test_vectors_from_another_model_are_ignored(model):
    add("Yesterday Again", "She relives the same Tuesday.")
    MovieEmbedding.objects.update(model="some/older-model")
    assert titles("time loop") == []


def test_search_works_without_the_model():
    add("The Last Vault", "Five thieves rob a bank.")  # the test settings turn the model off
    assert not MovieEmbedding.objects.exists()
    assert titles("thieves") == ["The Last Vault"]


def test_a_failing_model_does_not_break_search(monkeypatch):
    class Broken:
        def embed(self, texts):
            raise RuntimeError("out of memory")

    monkeypatch.setattr(embeddings, "_model", lambda: Broken())
    add("The Last Vault", "Five thieves rob a bank.")
    assert titles("thieves") == ["The Last Vault"]


@pytest.fixture
def real_model(settings):
    settings.SEARCH_EMBEDDINGS = True
    embeddings._model.cache_clear()
    if not embeddings.is_available():
        pytest.skip("run `manage.py embed_movies --download-only` first")
    yield
    embeddings._model.cache_clear()


def test_real_model_quality_does_not_regress(real_model):
    load_films()
    assert MovieEmbedding.objects.count() == Movie.objects.count() == 100
    summary = evaluation.summarise(evaluation.run(current_search))
    assert summary["ndcg@10"] >= NDCG_FLOOR, summary
