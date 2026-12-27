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
    ("kids", {"genres": [{"Family", "Animation"}]}),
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
    ("skip the hindi ones, i want romance", {"not_languages": {"Hindi"}, "genres": [{"Romance"}]}),
    ("i'm sick of thrillers, show me drama", {"not_genres": {"Thriller"}, "genres": [{"Drama"}]}),
    ("comedies minus the love story", {"genres": [{"Comedy"}], "not_genres": {"Romance"}}),
    ("not in the mood for horror", {"not_genres": {"Horror"}}),
    ("can't stand romance", {"not_genres": {"Romance"}}),
    ("no more horror", {"not_genres": {"Horror"}}),
    ("non-hindi thriller", {"genres": [{"Thriller"}], "not_languages": {"Hindi"}}),
    ("nothing but comedy", {"genres": [{"Comedy"}]}),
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
    ("over two and a half hours", {"min_minutes": 150}),
    ("nothing longer than 100 minutes", {"max_minutes": 100}),
    ("no more than 2 hours", {"max_minutes": 120}),
    ("not over 90 minutes", {"max_minutes": 90}),
    ("i don't want a film that runs over 2 hours", {"max_minutes": 120}),
    ("i can't sit through more than 100 minutes", {"max_minutes": 100}),
    ("not under 2 hours", {"min_minutes": 120}),
    ("over 1 hour but not over 2 hours", {"min_minutes": 60, "max_minutes": 120}),
    ("no horror, over 2 hours", {"not_genres": {"Horror"}, "min_minutes": 120}),
    ("no more than 200 coins", {"max_price": 200}),
    ("i don't want to spend more than 200 rupees", {"max_price": 200}),
    ("not under 200 coins", {}),  # there is no minimum price, but it must not become a maximum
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


def test_words_that_also_appear_in_plots_are_kept_for_ranking():
    assert parse("kids who skip school").text == "kid skip school"
