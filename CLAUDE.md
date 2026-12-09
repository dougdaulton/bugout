# CLAUDE.md — Bugout

Orientation for a coding agent picking up this repo.

## What this is

**Bugout** — a personal wildfire + evacuation-zone map for the Spokane area. Anyone can browse
the map (fire, evacuation zones, alerts) without an account. Sign in with Google to drop
landmarks (home, rally points, people) and see at a glance which evacuation zone each sits in
(color-graded by level), plus a driving-route "is the way out safe?" check. Which API routes are
public and which need a member is set in `backend/app/api/v1/data.py` (its docstring).
**Planning aid only — not an official alert tool** (for life-safety, defer to Alert
Spokane/CodeRed and Watch Duty). See [`README.md`](./README.md) for the full feature list and
env setup.

## Stack

**Python owns the logic.** `backend/` is a FastAPI + SQLAlchemy 2 (async) +
Alembic service on Python 3.12 (uv). Its package is `backend/app/`: a pure
`domain/` (no web, SQL or Sane imports) behind ports, with `adapters/sql` and
`adapters/standalone` implementing them, `api/` serving `/api/v1`, and `main.py`
as the entrypoint. It follows Sane's conventions (tenant_id/persona_id with one
scoped read, error envelope, hashed server-side sessions), so moving onto
`sane-core` means swapping adapters; see `docs/SANE.md`. The Next.js 15 app
(`frontend/`, pnpm) is screens only; it proxies `/api/*` to the backend.
The earlier no-login versions stay in the private bugout-alpha repository
(see `docs/HISTORY.md`).

## Where code lives

Sane App Dev Standard layout: one tree at the repo root, in the shape
`sane init` writes. `backend/`, `frontend/`, `deploy/` (compose files +
Dockerfiles), `scripts/` (`dev.sh`, `test.sh`, `with-secrets.sh`) and
`.env.example` (the secrets template: every key, no values; `.env` is
git-ignored and its `SECRETS_PROVIDER` switch picks the file itself or
1Password). There is no `code/`, `proto/` or `prime/` folder: Bugout is a
prototype because of the adapters it runs, and the move onto sane-core is one
pull request (tag `proto-final` first). The demo (`demo.bugout.report`) is the
same code with `DEMO=1` (`deploy/compose.demo.yml`, see `docs/DEMO.md`).
Governance (`charter/`, `.specify/`, `docs/`, this file, `README.md`) sits
beside it.

Key seams for the sane-core port: `backend/app/domain/ports.py` (what the
domain needs), `backend/app/adapters/` (swap for Sane adapters),
`backend/app/api/deps.py` (where the tenant scope comes from).

## Run it

```bash
scripts/dev.sh     # Postgres in Docker, API :8000, screens :3000 (demo mode without 1Password)
scripts/test.sh    # ruff, pytest (incl. alembic check + geospatial eval), tsc, eslint, build
                   # --postgres adds Postgres tests, --e2e the Playwright smoke tests
```

CI (`.github/workflows/ci.yml`) runs the same plus Docker builds and Sane's shared gates
(security, licences, tenant isolation, accessibility; vendored as `sane-*.yml` because
tortu-community/sane is private); `.github/scripts/guard.py` fails CI if an app folder or its
tests go missing, or a committed `.env*` holds a value.
See `README.md` for the secrets list.

## Data sources

Active fire = NIFC WFIGS perimeters/incident points. Evacuation zones = the official SREC
vector service (same data behind Spokane County's lookup map) — polygons, not pixels. Note:
the SREC service typically only publishes zone polygons while an order is active, so an empty
evac overlay with fire showing is expected, not a bug.

## Governance

Inherits tortu-brain canon **v3.0.0** via `charter/bugout-definition.yaml` (`derived_from:
v3.0.0`, `owner_agent: bugout`, `stack: mixed`: the Sane app profile, a Python backend plus
Next.js screens). The constitution (`.specify/memory/constitution.md`, 3.0.1): 2.0.0 retired
DEV-1 and reversed DEV-2 (CI runs a per-repo test suite); 3.0.0 made sign-up open with a
proved email (Principle IV). Built through GitHub Spec Kit in-repo
(`.specify/`, P95).
