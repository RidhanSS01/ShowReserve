"""The evaluation set must be sound, and search must not get worse on it."""

import pytest

from catalog import evaluation
from catalog.evaluation import ndcg_at, recall_at
from catalog.management.commands.evaluate_search import current_search, load_films

# Raise this whenever search improves, so the gain cannot be lost unnoticed.
NDCG_FLOOR = 0.68


def test_labels_are_consistent():
    films, queries = evaluation.load_films(), evaluation.load_queries()
    titles = {f["title"] for f in films}
    assert len(titles) == len(films)
    assert len({q["query"] for q in queries}) == len(queries)
    rule_keys = {
        "language", "not_language", "any_genre", "all_genres", "not_genre", "min_minutes", "max_minutes",
    }
    for q in queries:
        assert ("titles" in q) != ("rule" in q), q
        assert q["split"] in {"dev", "test", "fresh"}, q
        assert set(q.get("titles", [])) <= titles, q  # a misspelt title would silently count as a miss
        assert set(q.get("rule", {})) <= rule_keys, q  # an unknown key would silently match everything
        # Only the no_answer category may have nothing to find.
        assert bool(evaluation.relevant_titles(q, films)) == (q["category"] != "no_answer"), q


def test_rules():
    film = {"language": "Tamil", "genres": ["Comedy", "Drama"], "duration_minutes": 100}
    assert evaluation.matches(film, {"language": ["Tamil"], "any_genre": ["Comedy", "Horror"], "max_minutes": 100})
    assert not evaluation.matches(film, {"all_genres": ["Comedy", "Horror"]})
    assert not evaluation.matches(film, {"any_genre": ["Comedy"], "not_genre": ["Drama"]})
    assert not evaluation.matches(film, {"not_language": ["Tamil"]})
    assert not evaluation.matches(film, {"min_minutes": 101})


def test_metrics():
    assert recall_at(5, ["a", "x", "b"], {"a", "b"}) == 1
    assert recall_at(2, ["a", "x", "b"], {"a", "b", "c"}) == 0.5  # only 2 slots, so 2 is the most possible
    assert recall_at(5, [], {"a"}) == 0
    assert ndcg_at(10, ["a", "b", "x"], {"a", "b"}) == 1
    assert ndcg_at(10, ["x", "a"], {"a"}) == pytest.approx(0.6309, abs=1e-4)  # 1 / log2(3)


@pytest.mark.django_db
def test_search_quality_does_not_regress():
    load_films()
    summary = evaluation.summarise(evaluation.run(current_search))
    assert summary["ndcg@10"] >= NDCG_FLOOR, summary
