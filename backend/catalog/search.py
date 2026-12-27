"""Smart movie search, built in-house (no external AI service or API key).

Understands queries like "funny tamil movie under 2 hours tonight below 200":
  1. parse(): pull out structured filters (language, genre, runtime, price, day)
  2. rank(): score what is left of the query against each movie with TF-IDF
     cosine similarity, after expanding everyday words ("funny" -> comedy).

The quality is measured, not assumed: see catalog/tests/test_search.py, which
computes precision over a labelled query set.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass, field

STOPWORDS = frozenset(
    "a an and are at be by film films for from i in is it its me movie movies of on or show shows "
    "some something that the their this to want watch with".split()
)

SYNONYMS = {
    "funny": "comedy", "hilarious": "comedy", "laugh": "comedy",
    "scary": "horror", "spooky": "horror",
    "romantic": "romance", "love": "romance",
    "space": "sci-fi", "scifi": "sci-fi", "futuristic": "sci-fi",
    "kids": "family", "children": "family",
    "suspense": "thriller", "tense": "thriller",
    "detective": "mystery", "puzzle": "mystery",
    "emotional": "drama",
}


@dataclass
class Query:
    text: str = ""
    language: str | None = None
    genres: set[str] = field(default_factory=set)
    max_minutes: int | None = None
    max_price: int | None = None
    day_offset: int | None = None  # 0 = today, 1 = tomorrow


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    out = []
    for w in words:
        if w in STOPWORDS:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # crude singular: "kites" -> "kite"
        out.append(w)
    return out


def parse(raw: str, languages: list[str], genres: list[str]) -> Query:
    text = f" {raw.lower()} "
    q = Query()

    def take(pattern):
        nonlocal text
        match = re.search(pattern, text)
        if match:
            text = text[: match.start()] + " " + text[match.end():]
        return match

    if m := take(r"\b(?:under|below|less than|shorter than)\s+(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?)\b"):
        value = float(m.group(1))
        q.max_minutes = int(value * 60 if m.group(2).startswith("h") else value)
    if m := take(r"\b(?:under|below|less than|cheaper than|max)\s+(?:rs\.?\s*|coins?\s*)?(\d+)(?:\s*coins?)?\b"):
        q.max_price = int(m.group(1))
    if take(r"\b(?:today|tonight)\b"):
        q.day_offset = 0
    elif take(r"\btomorrow\b"):
        q.day_offset = 1
    for lang in languages:
        if take(rf"\b{re.escape(lang.lower())}\b"):
            q.language = lang
            break

    known = {g.lower(): g for g in genres}
    for word in re.findall(r"[a-z]+(?:-[a-z]+)*", text):
        target = SYNONYMS.get(word, word)
        if target in known:
            q.genres.add(known[target])
            take(rf"\b{re.escape(word)}\b")
    q.text = " ".join(tokenize(text))
    return q


def rank(query_text: str, documents: dict[int, str]) -> dict[int, float]:
    """TF-IDF cosine similarity of the query against {id: text}. Only matches are returned."""
    terms = tokenize(query_text)
    if not terms or not documents:
        return {}
    tokens = {key: Counter(tokenize(text)) for key, text in documents.items()}
    n = len(tokens)
    df = Counter(term for counts in tokens.values() for term in counts)
    idf = {term: math.log((1 + n) / (1 + seen)) + 1 for term, seen in df.items()}

    def vector(counts):
        vec = {t: (1 + math.log(c)) * idf.get(t, 0.0) for t, c in counts.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    wanted = vector(Counter(terms))
    scores = {}
    for key, counts in tokens.items():
        doc = vector(counts)
        score = sum(weight * doc.get(term, 0.0) for term, weight in wanted.items())
        if score > 0:
            scores[key] = score
    return scores
