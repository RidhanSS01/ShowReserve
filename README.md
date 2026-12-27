# ShowReserve

Movie seat booking that stays correct when everyone clicks at once: time-limited seat
holds, a coin wallet with an auditable ledger, and natural-language movie search.

**Stack:** Django 5.2 · django-ninja · PostgreSQL · Redis · React · Vite · Tailwind

## Highlights

- **No double booking.** Seats are claimed with a single conditional `UPDATE`, backed by a partial unique index.
- **Safe payments.** The wallet cannot go negative, confirming is idempotent, and `balance == sum(ledger)`.
- **Holds expire by themselves.** Expired seats are reclaimed on the next request; no scheduler needed for correctness.
- **Race conditions are tested** with real threads against PostgreSQL (20 users, 1 seat, 1 winner).
- **Smart search** ("funny tamil movie under 2 hours"): filter parsing plus TF-IDF, scored against a labelled query set. No external AI service.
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
python manage.py runserver
```

```bash
cd frontend
npm install && npm run dev       # http://localhost:5173
```

Demo logins: `demo / Demo@12345` and `admin / Admin@12345`. In development, emails
(including sign-up codes) are printed in the backend terminal.

API docs: http://localhost:8000/api/v1/docs

## Test

```bash
cd backend
pytest                                                   # SQLite; race tests are skipped
createdb showreserve
DATABASE_URL=postgresql://localhost/showreserve pytest   # everything
```

## Design

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
