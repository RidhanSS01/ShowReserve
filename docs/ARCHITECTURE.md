# Architecture

```
Browser (React) ──/api/v1──▶ nginx ──▶ Django + ninja ──▶ PostgreSQL
                                             │
                                             └──▶ Redis (rate limits, cooldowns)
```

| App | Owns |
|-----|------|
| `accounts` | users, sign-up codes, wallet and ledger |
| `catalog` | movies, screens, shows, search |
| `bookings` | seats, holds, bookings, tickets |
| `assistant` | booking assistant: tools, model adapters, evaluation |

Views stay thin; business rules live in each app's `services.py` (and `wallet.py`).

## Seat lifecycle

```
available ──hold──▶ held ──pay──▶ booked ──cancel──▶ available
    ▲                 │
    └─expire/release──┘
```

## Decisions and trade-offs

**Claiming seats.** `UPDATE ... WHERE status='available' OR hold expired`, then require that
the number of rows updated equals the number requested, else roll back. PostgreSQL
re-checks the condition after waiting on a row lock, so one request wins. Rows are locked
in primary-key order first to avoid deadlocks.
*Alternative:* a Redis lock per seat. Faster under heavy load, but it adds a second source of truth.

**Payments.** Debit is `UPDATE ... SET balance = balance - x WHERE balance >= x`. Booking,
debit, ledger row and seat updates commit together. The hold's expiry is checked only after
every lock is held, so waiting can't lead to paying for a hold that has lapsed.
*Trade-off:* payments for the same show are serialised. The transaction is short; if it
became a bottleneck, the show lock could be replaced by a shared lock.

**Lock order.** Every flow locks show → hold → booking → seats (by primary key) → user, and
takes all its seats in one ordered query. Sharing one order is what prevents deadlocks.

**Django admin** is read-only for bookings, seats, shows and screens. Edits there would skip
refunds, seat generation and overlap checks, so changes go through the services.

**Idempotency.** Hold, confirm and top-up accept an `Idempotency-Key` header. Repeating a request
with the same key returns the first response instead of running it again.

- The key is saved in the same transaction as the action, so a crash can't separate the two.
- A duplicate sent at the same moment waits for the first, then gets the same answer.
- Refusals aren't remembered: after "insufficient balance", top up and retry with the same key.
- The same key on a different request is refused (422). Keys are per user and deleted after a day.
- Confirm is safe even without a key, because `Booking.hold_id` is unique.

**Abuse limits.** A user can hold seats for one show three times an hour without paying.
Sign-in allows ten attempts per account per 15 minutes, on top of the per-IP limit. The
trade-off: someone who knows a username can lock that account out for 15 minutes.

**Check-in.** Staff open the ticket from its QR code and check it in once, from an hour before
the show until it ends. The customer can't cancel a used ticket.

**Money** is integer coins. Never floats.

**Deleting.** Movies and screens are archived, shows are cancelled with full refunds, and
bookings are kept.

**Auth.** Session cookies (HttpOnly) with CSRF, because the only client is a same-origin web
app. A mobile or third-party client would call for tokens.

**Email** is sent inside the request. A queue (Celery or an outbox table) is the next step
if latency matters.

**Search** applies strict filters (language, genre, runtime, price, day), then orders what is left by
meaning and keywords. Scores for each step are in [SEARCH_EVALUATION.md](SEARCH_EVALUATION.md).

- The embedding model runs inside each web worker: no outside service, but about 420 MB of memory each.
- If the model is missing or fails, search falls back to filters and keywords.
- Vectors are compared one by one, with no vector index. That is exact and fine for hundreds of
  movies; many thousands would need one, plus PostgreSQL full-text search in place of TF-IDF.
- Saving a movie re-embeds it. After changing the model or a bulk import, run `embed_movies`.
- `db/Dockerfile` adds pgvector to the Alpine image. The ready-made Debian image sorts text
  differently, which can corrupt the indexes of an existing Alpine database.

**Booking assistant.** The model understands the request; code does everything that must be exact.
Scores are in [ASSISTANT_EVALUATION.md](ASSISTANT_EVALUATION.md).

- It has four tools: find shows, hold seats, release the hold, read the account. None can pay or
  cancel a booking, so no prompt can make it do that. The user comes from the session, not the model.
- Dates, adjacent seats and the budget are handled in Python.
- Rules the model tended to break are enforced in code (`TurnRules`). For example, after a refusal it
  can't retry the same show without the budget; it has to ask the user first.
- The page shows the hold from the database, whatever the model says.
- Models are swappable: `assistant/providers.py` is the only file that knows about Ollama.
- The conversation is kept in Redis for 30 minutes and never logged.
- An answer takes seconds, so gunicorn runs threads: a slow answer holds up one thread, not a worker.

## Known limitations

- No real payment gateway.
- The seat map refreshes on conflict, not live.
- The browser test run during development is not part of the repo or CI.
