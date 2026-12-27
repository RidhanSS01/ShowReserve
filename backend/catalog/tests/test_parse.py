"""What each query is understood to mean."""

import pytest

from catalog.search import fix_typos, parse

VOCABULARY = {"chess", "grandma", "viral", "kabaddi", "ghost"}


def fields(raw):
    """Only the fields that differ from an empty query, without the ranking text."""
    empty = parse("")
    return {k: v for k, v in vars(parse(raw)).items() if k != "text" and v != getattr(empty, k)}


@pytest.mark.parametrize(("raw", "expected"), [
    ("funny tamil movie with my friends", {"languages": {"Tamil"}, "genres": [{"Comedy"}]}),
    ("tamil or telugu action", {"languages": {"Tamil", "Telugu"}, "genres": [{"Action"}]}),
    ("sports drama", {"genres": [{"Sports"}, {"Drama"}]}),
    ("a romcom please", {"genres": [{"Romance"}, {"Comedy"}]}),
    ("comedy or thriller", {"genres": [{"Comedy", "Thriller"}]}),
    ("science fiction", {"genres": [{"Sci-Fi"}]}),
    ("something for my kids", {"genres": [{"Family", "Animation"}]}),
    ("kids who form a band", {}),  # a plot, not a request
    ("i love sci-fi", {"genres": [{"Sci-Fi"}]}),  # not romance
    ("a love story", {"genres": [{"Romance"}]}),
    ("korean movie", {"languages": {"Korean"}}),  # known even though the catalog has none
])
def test_languages_and_genres(raw, expected):
    assert fields(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [
    ("comedy but not romance", {"genres": [{"Comedy"}], "not_genres": {"Romance"}}),
    ("no horror or crime", {"not_genres": {"Horror", "Crime"}}),
    ("thriller, not in hindi", {"genres": [{"Thriller"}], "not_languages": {"Hindi"}}),
    ("i don't like horror", {"not_genres": {"Horror"}}),
    ("nothing scary", {"not_genres": {"Horror"}}),
    ("not too long, a drama", {"genres": [{"Drama"}]}),
    ("no idea, maybe a drama", {"genres": [{"Drama"}]}),
])
def test_negation(raw, expected):
    assert fields(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [
    ("under 2 hours", {"max_minutes": 120}),
    ("under two hours", {"max_minutes": 120}),
    ("under an hour and a half", {"max_minutes": 90}),
    ("longer than 140 minutes", {"min_minutes": 140}),
    ("under 200 coins tomorrow", {"max_price": 200, "day_offset": 1}),
    ("max 200 rupees", {"max_price": 200}),
    ("turbo max 3", {}),
    ("under 9999999999999999999999 hours", {"max_minutes": 600_000}),
])
def test_numbers(raw, expected):
    assert fields(raw) == expected


@pytest.mark.parametrize(("raw", "fixed"), [
    ("telgu comdey", "telugu comedy"),
    ("kabadi", "kabaddi"),
    ("grandma goes virl", "grandma goes virl"),  # too short to correct safely
    ("prime minister", "prime minister"),  # not "crime"
    ("under 2 hours for children", "under 2 hours for children"),
])
def test_typos(raw, fixed):
    assert fix_typos(raw, VOCABULARY) == fixed
