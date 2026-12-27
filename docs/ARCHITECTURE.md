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
debit, ledger row and seat updates commit together. Lock order is always show → hold, so
paying and cancelling a show can't deadlock.
*Trade-off:* payments for the same show are serialised. The transaction is short; if it
became a bottleneck, the show lock could be replaced by a shared lock.

**Idempotency.** `Booking.hold_id` is unique, so retrying a confirm returns the same booking.

**Money** is integer coins. Never floats.

**Deleting.** Movies and screens are archived, shows are cancelled with full refunds, and
bookings are kept.

**Auth.** Session cookies (HttpOnly) with CSRF, because the only client is a same-origin web
app. A mobile or third-party client would call for tokens.

**Email** is sent inside the request. A queue (Celery or an outbox table) is the next step
if latency matters.

**Search** is filters plus TF-IDF computed per request. Fine for hundreds of movies; a larger
catalog would need PostgreSQL full-text search or embeddings.

## Known limitations

- No real payment gateway.
- The seat map refreshes on conflict, not live.
- The browser test run during development is not part of the repo or CI.
