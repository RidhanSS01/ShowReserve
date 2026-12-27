"""Search quality is measured against a labelled query set, not eyeballed."""

from datetime import date

import pytest

from catalog import services
from catalog.management.commands.seed_demo import MOVIES

pytestmark = pytest.mark.django_db

# query -> titles a reasonable person would expect
LABELLED = {
    "funny movie": {"Chai & Chaos"},
    "tamil": {"Chai & Chaos"},
    "something set in space": {"Orbit of Glass"},
    "love story over radio": {"Monsoon Signals"},
    "hindi romance": {"Monsoon Signals"},
    "railway midnight train": {"Night Shift at Platform 9"},
    "kids adventure with kites": {"Paper Kites"},
    "old cinema": {"The Last Projectionist"},
    "drama": {"The Last Projectionist", "Monsoon Signals"},
    "english movie under 2 hours": {"The Last Projectionist", "Night Shift at Platform 9"},
    "scary": set(),
}


@pytest.fixture
def catalogue(db):
    for title, minutes, language, genres, description in MOVIES:
        services.create_movie(title=title, description=description, duration_minutes=minutes,
                              language=language, genres=genres, release_date=date(2026, 1, 1))


def test_precision_and_recall_on_labelled_queries(catalogue):
    hits = returned = expected = 0
    misses = {}
    for query, wanted in LABELLED.items():
        got = {m.title for m in services.search_movies(query)}
        hits += len(got & wanted)
        returned += len(got)
        expected += len(wanted)
        if got != wanted:
            misses[query] = got
    precision, recall = hits / returned, hits / expected
    print(f"\nsearch precision={precision:.2f} recall={recall:.2f} misses={misses}")
    assert precision >= 0.9 and recall >= 0.9, misses


def test_price_and_day_filters_use_real_showtimes(show):
    assert services.search_movies("tomorrow under 150 coins")
    assert not services.search_movies("under 50 coins")
