"""Smart movie search, built in-house (no external AI service or API key).

Understands queries like "funny tamil movie under 2 hours tonight, no romance":
  1. parse(): turn language, genre, runtime, price and day into strict filters,
     including negated ones, after fixing typos.
  2. rank(): score the films that pass by TF-IDF similarity to the rest of the query.
     services.search_movies() combines this with similarity of meaning (embeddings.py).

Filters decide which films qualify. The remaining words only decide their order, so
an extra "with my friends" can never empty the results.

The quality is measured, not assumed: see docs/SEARCH_EVALUATION.md.
"""

import math
import re
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field

# Words that say nothing about a film. They are ignored when ranking.
STOPWORDS = frozenset(
    "a about all am an and any anything are as at be best but by can classic could do does during film films find for "
    "from get give good great had has have he her his how i im in into is it its just let like looking me more movie "
    "movies my need new nice of on one or our picture please recommend recommendation really she should show shows "
    "some someone something suggest than that the their them there these they thing think this those to too tonight "
    "today tomorrow us very want was watch watching we weekend what when where which who whose will with would you "
    "your not no non without except nothing ones".split()
)

# How people ask for a genre. Each phrase means "one of these genres". Longest phrase first.
_GENRE_WORDS = {
    ("Action",): "action|action-packed",
    ("Adventure",): "adventure|adventurous",
    ("Animation",): "animation|animated|anime|cartoon",
    ("Comedy",): "comedy|comedies|comedic|comic|funny|hilarious|humorous|humour|humor|laugh|silly",
    ("Crime",): "crime|gangster",
    ("Documentary",): "documentary|docu",
    ("Drama",): "drama|dramatic|emotional",
    ("Family", "Animation"): "kids movie|kids film|kids show|children's movie|children's film",
    ("Family",): "family",
    ("Fantasy",): "fantasy",
    ("Historical",): "historical|history|period drama",
    ("Horror",): "horror|scary|spooky|creepy|terrifying|frightening",
    ("Musical",): "musical",
    ("Mystery",): "mystery|mysteries|whodunit|whodunnit|detective|puzzle",
    ("Romance",): "romance|romantic|love story|love stories|in love",
    ("Sci-Fi",): "sci-fi|sci fi|scifi|science fiction|futuristic|space",
    ("Sports",): "sports|sport|sporting",
    ("Thriller",): "thriller|suspense|suspenseful|tense",
}
GENRE_PHRASES = {phrase: genres for genres, words in _GENRE_WORDS.items() for phrase in words.split("|")}

# Recognised even when the catalog has none, so "korean movie" finds nothing instead of anything.
LANGUAGES = (
    "Arabic Assamese Bengali Bhojpuri Cantonese Chinese Danish Dutch English French German Gujarati Hindi Indonesian "
    "Italian Japanese Kannada Korean Malayalam Mandarin Marathi Nepali Norwegian Odia Persian Polish Portuguese "
    "Punjabi Russian Sinhala Spanish Swedish Tamil Telugu Thai Turkish Ukrainian Urdu Vietnamese"
).split()

_NEGATION = (
    r"(?:(?:not|isn'?t) (?:really )?(?:in the mood for|into|interested in|keen on|a fan of)"
    r"|not|no|non|nothing|without|except|excluding|anything but|other than|isn'?t|hate|can'?t stand"
    r"|(?:do not|don'?t) (?:want|like|need|feel like|show me|give me))"
)
# These also turn up in plots ("kids who skip school"), so they only count right before a genre or language.
_SKIP = r"(?:skip|avoid|minus|exclude|leave out|(?:sick|tired|bored|enough) of|(?:bored|fed up) with)"
# Words that may stand between a negation and what it negates: "not another", "sick of all the".
_NEGATION_FILLER = (
    r"(?:(?:a|an|any|anything|something|another|the|all|these|those|more|in|to|watch|see|too|so|very|really|is)\s+)*"
)
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4}
_AMOUNT = r"(\d+(?:\.\d+)?|an?|one|two|three|four)"
_AND_A_HALF = r"(\s+and\s+a\s+half)?"
_LENGTH = rf"{_AMOUNT}{_AND_A_HALF}\s*(hours?|hrs?|h|minutes?|mins?)\b{_AND_A_HALF}"
_AT_MOST = r"\b(?:under|below|less than|shorter than|within|at most|up to)\s+"
_AT_LEAST = r"\b(?:over|above|more than|longer than|at least)\s+"
# Turns a limit around: "nothing longer than", "don't want a film that runs over".
_REVERSED = (
    rf"(\b(?:{_NEGATION}|never|can'?t|(?:do|does|is|are|should|must|wo)n'?t)\s+"
    r"(?:(?:a|an|any|anything|something|one|ones|movies?|films?|shows?|tickets?|that|that's|which|is|are|be|to|the|much"
    r"|too|do|have|want|watch|see|sit|through|go|goes|going|runs?|running|lasts?|lasting|costs?|costing|priced|spend|pay)\s+)*)"
)
_CURRENCY = r"(?:coins?|rs|rupees)"
_PRICE = r"(?:rs\.?\s*|coins?\s*)?(?P<price>\d+)"
_CHEAPER = rf"(?:under|below|less than|cheaper than)\s+{_PRICE}(?:\s*{_CURRENCY})?\b"


@dataclass
class Query:
    text: str = ""
    languages: set[str] = field(default_factory=set)  # any of these
    not_languages: set[str] = field(default_factory=set)
    genres: list[set[str]] = field(default_factory=list)  # one from every group
    not_genres: set[str] = field(default_factory=set)
    min_minutes: int | None = None
    max_minutes: int | None = None
    max_price: int | None = None
    day_offset: int | None = None  # 0 = today, 1 = tomorrow

    @property
    def has_filters(self) -> bool:
        return bool(
            self.languages or self.not_languages or self.genres or self.not_genres
            or any(v is not None for v in (self.min_minutes, self.max_minutes, self.max_price, self.day_offset))
        )


def words_in(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[-'][a-z0-9]+)*", text.lower())


def tokenize(text: str) -> list[str]:
    out = []
    for w in words_in(text):
        w = w.removesuffix("'s")
        if w in STOPWORDS:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # crude singular: "kites" -> "kite"
        out.append(w)
    return out


def _edits(a: str, b: str, limit: int) -> int:
    """Edit distance where swapping two neighbouring letters counts as one. Stops caring past `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, previous = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        before, previous = previous, current
    return previous[-1]


_FILTERS = {
    **{phrase: ("genre", names) for phrase, names in GENRE_PHRASES.items()},
    **{name.lower(): ("language", (name,)) for name in LANGUAGES},
}
FILTER_WORDS = frozenset(word for phrase in _FILTERS for word in phrase.split())
# Words the patterns in parse() look for, so they must survive typo correction.
_SYNTAX_WORDS = frozenset(
    "under below shorter within above longer cheaper hours minutes coins rupees three except excluding other "
    "children daughter daughters small young little romcom romcoms minus avoid exclude enough tired bored".split()
)


def fix_typos(raw: str, vocabulary: Collection[str]) -> str:
    """Replace words we don't know with the closest one we do: "telgu" -> "telugu".

    Cautious on purpose: the first letter must match and short words are left alone.
    """
    known = FILTER_WORDS | _SYNTAX_WORDS | set(vocabulary)

    def fix(match):
        word = match.group()
        if len(word) < 5 or word in known or word in STOPWORDS or word.removesuffix("s") in known:
            return word
        limit = 2 if len(word) >= 8 else 1
        best = min(
            ((_edits(word, k, limit), k not in FILTER_WORDS, k) for k in known if k[0] == word[0]),
            default=(limit + 1,),
        )
        return best[-1] if best[0] <= limit else word

    return re.sub(r"[a-z]+(?:-[a-z]+)*", fix, raw.lower())


def parse(raw: str) -> Query:
    text = f" {raw.lower().replace('’', "'")} "
    q = Query()

    def take(pattern):
        nonlocal text
        match = re.search(pattern, text)
        if match:
            text = text[: match.start()] + " " + text[match.end():]
        return match

    def minutes(match) -> int:
        _, amount, half_before, unit, half_after = match.groups()
        value = 1 if amount in ("a", "an") else _NUMBER_WORDS.get(amount) or float(amount)
        value += 0.5 if half_before or half_after else 0
        return int(min(value, 10_000) * (60 if unit.startswith("h") else 1))

    for words, is_maximum in ((_AT_MOST, True), (_AT_LEAST, False)):
        while m := take(f"{_REVERSED}?{words}{_LENGTH}"):
            if is_maximum != bool(m.group(1)):
                q.max_minutes = minutes(m)
            else:
                q.min_minutes = minutes(m)
    # A bare "max 3" could be part of a title, so "max" needs a currency.
    take(rf"{_REVERSED}{_CHEAPER}")  # "not under 200 coins": there is no minimum price to set
    if m := (take(rf"{_REVERSED}(?:over|above|more than|more expensive than)\s+{_PRICE}\s*{_CURRENCY}\b")
             or take(rf"\b{_CHEAPER}")
             or take(rf"\bmax\s+{_PRICE}\s*{_CURRENCY}\b")):
        q.max_price = int(m["price"])
    if take(r"\b(?:today|tonight)\b"):
        q.day_offset = 0
    elif take(r"\btomorrow\b"):
        q.day_offset = 1

    # "for my kids" is a request for a kind of film; "kids who form a band" is a plot.
    if take(r"\b(?:for|with) (?:my |our |the |small |young |little )*(?:kids?|child|children|sons?|daughters?)\b"
            r"|^\s*(?:kids?|children)\s*$"):
        q.genres.append({"Family", "Animation"})

    text = re.sub(r"\brom-?coms?\b", "romantic comedy", text)
    phrase = "|".join(re.escape(p) for p in sorted(_FILTERS, key=len, reverse=True))

    # "not hindi", "no horror or crime": the negation covers the whole list.
    listed = rf"((?:{phrase})s?(?:\s*(?:,|or|and|nor)\s*(?:{phrase})s?)*)\b"
    while m := take(rf"\b(?:{_NEGATION}|{_SKIP})[\s-]+{_NEGATION_FILLER}{listed}"):
        for found in re.findall(rf"\b({phrase})s?\b", m.group(1)):
            kind, names = _FILTERS[found]
            (q.not_genres if kind == "genre" else q.not_languages).update(names)
    take(rf"\b{_NEGATION}\s+{_NEGATION_FILLER}[a-z]+")  # "no ghosts": at least don't rank films with ghosts first

    either_or = re.search(rf"\b(?:{phrase})s? or (?:{phrase})s?\b", text)
    wanted = []
    for m in re.finditer(rf"\b({phrase})s?\b", text):
        kind, names = _FILTERS[m.group(1)]
        if kind == "language":
            q.languages.update(names)
        elif set(names) not in wanted:
            wanted.append(set(names))
    if either_or and wanted:
        wanted = [set().union(*wanted)]
    q.genres += wanted

    # Genre words stay in the text, since a film's description may use them too. Languages never help.
    text = re.sub(rf"\b(?:{'|'.join(x.lower() for x in LANGUAGES)})\b", " ", text)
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
