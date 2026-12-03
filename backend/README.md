# Bugout backend

Python owns Bugout's logic: landmarks, evacuation-zone grading, the route-danger
check, alerts, address lookup, sign-in and the invite list. The Next.js app in
`../frontend/` only renders screens and calls this API (it proxies `/api/*` here).

```
app/
  main.py      entrypoint (uvicorn app.main:create_app)
  domain/      pure logic: no FastAPI, SQL, HTTP or Sane
    ports.py   what the domain needs (Protocols)
    views.py   view models the screens render
  adapters/
    sql/         repositories, sessions, magic links
    standalone/  ArcGIS, NWS, Nominatim, ORS, Resend
  api/         /api/v1 routers, errors, dependencies
alembic/       migrations (0001-0003)
eval/          geospatial cases and scorer (run.py)
```

## Run

```bash
uv sync
uv run alembic upgrade head         # needs DATABASE_URL (../scripts/dev.sh does all of this)
uv run uvicorn app.main:create_app --factory --port 8000
```

API docs: http://localhost:8000/api/v1/docs

Quick local run with no Postgres and fictional data:

```bash
DATABASE_URL=sqlite+aiosqlite:///./bugout.db DEMO=1 uv run alembic upgrade head
DATABASE_URL=sqlite+aiosqlite:///./bugout.db DEMO=1 uv run uvicorn app.main:create_app --factory --port 8000
```

## Test

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run python eval/run.py           # the geospatial eval's score table
```

Set `TEST_POSTGRES_URL=postgresql+asyncpg://...` to also run the repository and
migration tests against Postgres.
