# ShowReserve

Movie seat booking that stays correct when everyone clicks at once: time-limited seat
holds, a coin wallet with an auditable ledger, and natural-language movie search.

![Home page: the next film to start, search, and a poster for each film](docs/screenshots/home.png)
![Choosing seats under a glowing screen, with the order shown as a ticket](docs/screenshots/seats.png)

**Stack:** Django 5.2 · django-ninja · PostgreSQL + pgvector · Redis · React · Vite · Tailwind

## Highlights

- **No double booking.** Seats are claimed with a single conditional `UPDATE`, backed by a partial unique index.
- **Safe payments.** The wallet cannot go negative, retries are safe (`Idempotency-Key`), and `balance == sum(ledger)`.
- **Holds expire by themselves.** Expired seats are reclaimed on the next request; no scheduler needed for correctness.
- **Race conditions are tested** with real threads against PostgreSQL (20 users, 1 seat, 1 winner).
- **Smart search** ("funny tamil movie under 2 hours"): filters, typo correction, keywords and local embeddings, scored on [209 labelled queries](docs/SEARCH_EVALUATION.md). No external AI service.
- **Booking assistant** (optional): "2 seats for a sci-fi movie tomorrow evening under 400 coins". A language model finds the show and holds the seats; it has no way to pay. Scored on [54 test conversations](docs/ASSISTANT_EVALUATION.md).
- **Abuse limits.** Capped unpaid seat holds, per-account sign-in attempts, and tickets that admit once.
- **Posters without image files.** Each film without a poster link gets one drawn in code from its genre and title.
- Email-code sign-up, rate limiting, CSRF-protected sessions, request IDs, health check, OpenAPI docs.

## Run it

With Docker:

```bash
docker compose up --build        # http://localhost:8080
```

Without Docker (SQLite, two terminals):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate && python manage.py seed_demo
python manage.py embed_movies    # optional: search by meaning (downloads about 210 MB once)
python manage.py runserver
```

```bash
cd frontend
npm install && npm run dev       # http://localhost:5173
```

Demo logins: `demo / Demo@12345` and `admin / Admin@12345`. In development, emails
(including sign-up codes) are printed in the backend terminal.

API docs: http://localhost:8000/api/v1/docs

### Booking assistant

Off by default. It runs on a free model on your own machine, using [Ollama](https://ollama.com):

```bash
ollama pull qwen3.5:4b                                      # 3.3 GB
ASSISTANT_PROVIDER=ollama docker compose up --build         # with Docker
ASSISTANT_PROVIDER=ollama python manage.py runserver        # without
```

Then sign in and open "Assistant".

## Deploy

Production refuses to start without `DJANGO_SECRET_KEY`, `DATABASE_URL` (PostgreSQL), `REDIS_URL`
and `TRUSTED_PROXY_COUNT`. See [backend/.env.example](backend/.env.example).

The database needs the pgvector extension, and `migrate` must be allowed to create it. Run
`embed_movies` once after upgrading. Allow about 420 MB of memory per web worker for the search
model, or set `SEARCH_EMBEDDINGS=false` to search by filters and keywords only.

## Test

PostgreSQL needs the [pgvector](https://github.com/pgvector/pgvector#installation) extension.

```bash
cd backend
pytest                                                   # SQLite; race tests are skipped
createdb showreserve
DATABASE_URL=postgresql://localhost/showreserve pytest   # everything
```

## Design

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
