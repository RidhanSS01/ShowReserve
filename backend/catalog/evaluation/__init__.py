"""Measures search quality on a fixed, labelled data set. See docs/SEARCH_EVALUATION.md.

films.json    100 fictional films
queries.json  labelled queries. The right answer is either `titles` (judged by hand)
              or a `rule` checked against the film's metadata.

Each query belongs to a split. Tune on "dev"; look at "test" only to report results.
"""

import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median, quantiles

HERE = Path(__file__).parent


def load_films() -> list[dict]:
    return json.loads((HERE / "films.json").read_text(encoding="utf-8"))


def load_queries() -> list[dict]:
    return json.loads((HERE / "queries.json").read_text(encoding="utf-8"))


def matches(film: dict, rule: dict) -> bool:
    genres = set(film["genres"])
    return (
        ("language" not in rule or film["language"] in rule["language"])
        and film["language"] not in rule.get("not_language", [])
        and ("any_genre" not in rule or bool(genres & set(rule["any_genre"])))
        and genres >= set(rule.get("all_genres", []))
        and not genres & set(rule.get("not_genre", []))
        and rule.get("min_minutes", 0) <= film["duration_minutes"] <= rule.get("max_minutes", math.inf)
    )


def relevant_titles(query: dict, films: list[dict]) -> set[str]:
    if "titles" in query:
        return set(query["titles"])
    return {f["title"] for f in films if matches(f, query["rule"])}


def recall_at(k: int, ranked: list[str], relevant: set[str]) -> float:
    """Share of the k slots (or of all relevant films, if fewer) filled with a relevant film."""
    return len(set(ranked[:k]) & relevant) / min(k, len(relevant))


def ndcg_at(k: int, ranked: list[str], relevant: set[str]) -> float:
    """1.0 when the top k are as good as possible; relevant films count for less further down."""
    gain = sum(1 / math.log2(i + 2) for i, title in enumerate(ranked[:k]) if title in relevant)
    return gain / sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))


@dataclass
class Result:
    query: str
    category: str
    split: str
    relevant: set[str]
    ranked: list[str]
    milliseconds: float


def run(search: Callable[[str], list[str]]) -> list[Result]:
    """Send every query to `search`, which returns titles, best first."""
    films = load_films()
    results = []
    for q in load_queries():
        start = time.perf_counter()
        ranked = search(q["query"])
        elapsed = (time.perf_counter() - start) * 1000
        results.append(Result(q["query"], q["category"], q["split"], relevant_titles(q, films), ranked, elapsed))
    return results


def summarise(results: list[Result]) -> dict:
    """Queries with no right answer are scored apart: ranking metrics are undefined for them."""
    answerable = [r for r in results if r.relevant]
    unanswerable = [r for r in results if not r.relevant]
    times = [r.milliseconds for r in results]
    summary = {"queries": len(results), "p50_ms": median(times)}
    summary["p95_ms"] = quantiles(times, n=20)[-1] if len(times) > 1 else times[0]
    if answerable:
        summary["recall@5"] = mean(recall_at(5, r.ranked, r.relevant) for r in answerable)
        summary["ndcg@10"] = mean(ndcg_at(10, r.ranked, r.relevant) for r in answerable)
        summary["empty"] = mean(not r.ranked for r in answerable)
    if unanswerable:
        summary["correctly_empty"] = mean(not r.ranked for r in unanswerable)
    return summary
