# Search evaluation

How good is the movie search, measured rather than guessed? Every change to search is scored on
the same 209 labelled queries over the same 100 fictional films.

```bash
cd backend
python manage.py evaluate_search                  # filters + keywords + embeddings
python manage.py evaluate_search --keywords-only  # without embeddings
python manage.py evaluate_search --failures 10    # plus the worst dev queries
```

It runs in a temporary database, so it neither uses nor changes your own data.

## Results

nDCG@10, higher is better. **Fresh is the number to trust**: those queries were written after the
parser was finished (see [Method](#method)).

| System | dev | test | **fresh** | Correctly empty | Median time |
|---|---|---|---|---|---|
| Baseline: filters + TF-IDF | 0.33 | 0.36 | **0.19** | 12 of 13 | about 4 ms |
| Stage 1: better parser, no AI | 0.74 | 0.73 | **0.48** | 12 of 13 | about 5 ms |
| Stage 2: stage 1 + embeddings | 0.88 | 0.86 | **0.66** | 9 of 13 | about 16 ms |

"Correctly empty" counts the 13 queries with no right answer ("korean movie") that return nothing.
Times are for a laptop and vary from run to run.

By category, nDCG@10. The baseline column covers the original 161 queries; the others cover all 209.

| Category | Queries | Baseline | Stage 1 | Stage 2 | Example |
|---|---|---|---|---|---|
| keyword | 14 | 1.00 | 1.00 | 1.00 | haunted flat |
| title | 12 | 0.92 | 1.00 | 1.00 | turbo max 3 |
| attribute | 29 | 0.63 | 0.93 | 0.95 | tamil comedy |
| conversational | 25 | 0.02 | 0.90 | 0.95 | funny tamil movie with my friends |
| semantic | 50 | 0.21 | 0.25 | 0.77 | stuck in a time loop |
| mood | 10 | 0.18 | 0.56 | 0.62 | light hearted and silly |
| negation | 19 | 0.00 | 0.79 | 0.78 | comedy but not romance |
| typo | 19 | 0.14 | 0.97 | 0.97 | telgu action |
| hinglish | 18 | 0.08 | 0.32 | 0.37 | bhoot wali comedy |

### What each stage changed

1. **Parser.** Words left over after the filters only order the results; they no longer remove films.
   Negation ("not in hindi") and misspelt filter words are understood.
2. **Embeddings.** `BAAI/bge-base-en-v1.5` runs locally, so no query leaves the server. A film scores
   0.9 × meaning + 0.1 × keywords. Without a filter, it must share a word with the query or reach a
   similarity of 0.44.

**The cost of stage 2** is more wrong answers when nothing fits, because something is always
nearest. Raising the 0.44 threshold returns fewer of these, but loses real matches.

### Model choice

Best nDCG@10 on dev while keeping at least 75% of the no-answer queries empty:

| Model | nDCG@10 (dev) |
|---|---|
| **bge-base-en-v1.5** | **0.880** |
| bge-small-en-v1.5 | 0.829 |
| multilingual MiniLM | 0.829 |
| e5-small | 0.821 |
| all-MiniLM | 0.815 |

The multilingual model did not fix Hinglish either.

## Known gaps

The fresh queries exposed two faults, now fixed: limits read backwards ("nothing longer than 100
minutes" meant *at least* 100) and missed ways of saying no ("sick of", "skip the hindi ones").

| After that fix, nDCG@10 | dev | test | fresh | negation (19) |
|---|---|---|---|---|
| Keywords only | 0.74 | 0.73 | 0.58 | 1.00 |
| With embeddings | 0.88 | 0.86 | 0.76 | 1.00 |

**Don't quote these fresh and negation scores as results.** The fix was written with those queries in
view. On 24 newly written phrasings of limits and negation, the parser understood 16. Three of the
misses were then fixed too. For an unbiased overall score, use the 0.66 above until there is a new
fresh set.

Still not handled:

- "2 hours max", "must not exceed 2 hours", "hold the drama", "never horror", "skip the sad drama".
- "south indian languages".
- Hinglish is still weak.
- "star wars" matches films containing the word "war".

## Method

- **Labels.** Where a query is about language, genre or runtime, the answer is a rule checked against
  film metadata. Otherwise the relevant titles are listed by hand. Relevance is yes or no.
- **recall@5**: share of the top 5 slots (or of all relevant films, if fewer) filled correctly.
- **nDCG@10**: like recall, but a relevant film counts for less further down the list.
- **Splits.** The original 161 queries alternate between dev and test within each category. Tune on
  dev only; the command never lists test or fresh failures.
- **Why a fresh split?** The parser's author had also written the dev and test queries, so knew their
  wording. 48 more were written once the parser was frozen. The drop from 0.73 to 0.48 in stage 1
  shows how flattering the first two splits are. Any future tuning needs a new fresh set.
- **Guard.** `test_evaluation.py` (keywords) and `test_embeddings.py` (with the model) fail CI if
  nDCG@10 falls below the recorded floors.

## Limits

- Films, queries and labels were written together by one author (an AI assistant), not taken from
  real users. Use the scores to compare systems, not to predict real-world quality.
- The splits are small (43 to 77 scored queries): a difference of a few hundredths is noise.
- Price and showtime filters are not covered here. They have unit tests in `test_search.py`.
