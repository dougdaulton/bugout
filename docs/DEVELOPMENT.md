# Developing Bugout

How the code is laid out, how to run it, the secrets it needs and how it deploys. The short version is in the [README](../README.md).

## How it's built

All of the logic is Python. The screens are a thin Next.js app.

- **Backend** ([`backend/`](../backend)): FastAPI, SQLAlchemy 2
  (async), Alembic, Shapely, Python 3.12 with uv. A pure `domain/` (no web, SQL or
  HTTP imports) sits behind ports; `adapters/` implement them; `api/` serves
  `/api/v1`. Zone grading, landmarks, the route check, alerts, address lookup
  and the invite list all live here. Sign-in, sessions and user accounts are
  sane-core's (`/api/v1/auth/*`).
- **Screens** ([`frontend/`](../frontend)): Next.js 15, React 19,
  Tailwind 4, Leaflet. They render and call the API; Next proxies `/api/*` to it.
- **On sane-core.** The API runs on sane-core: its tables in the `sane` schema,
  its sign-in, users, sessions and group invites. Members are Sane users in
  Bugout's group. See [`docs/SANE.md`](SANE.md).
- **Maps on Sane.** The fire and evacuation layers, their colours and the
  route check's geometry run on Sane's maps plugin (`sane-plugin-maps`): it
  fetches and caches the feeds, and the screens read the layer styles and the
  zones of concern from the API. See [`docs/SANE.md`](SANE.md).
- **Layout** follows the Sane App Dev Standard: one tree at the repo root, in
  the shape `sane init` writes (`backend/`, `frontend/`, `deploy/`, `scripts/`
  and a committed secrets template, `.env.example`). The API already runs on
  sane-core (above). Still Bugout's own: the domain logic and its routes
  (landmarks, zone grading, the route check, alerts, address lookup, admin)
  and the screens, which don't use Sane's UI package yet.

## Run it locally

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with corepack
(pnpm), and Docker for the dev database.

```bash
scripts/dev.sh     # Postgres in Docker, API on :8000, screens on :3000
scripts/test.sh    # what CI runs; add --postgres and --e2e for more
```

Without a `.env`, `dev.sh` starts in demo mode. Copy
`.env.example` to `.env` to use real secrets (below).

### Secrets

[`.env.example`](../.env.example) lists every key, empty. Copy
it to `.env` (git-ignored) and set its `SECRETS_PROVIDER` switch:

- `env`: write the values into `.env`.
- `1password`: leave them empty; each one is fetched from 1Password when the app
  starts, from one item per environment (`bugout-<APP_ENV>`, such as
  `bugout-prod`) whose fields are labelled with the keys' names. Set `OP_VAULT`
  to the vault's ID. Bugout's own deployments use this.

`scripts/with-secrets.sh <command>` runs any command that way; `dev.sh` and the
deploy steps use it. Providers live in `scripts/secrets/providers/`, one module
each, so another password manager is one more file. CI fails if the repo commits
any `.env*` file but the template, or if the template holds a value.

| Variable | What it's for |
|---|---|
| `SECRET_KEY` / `CONNECTIONS_MASTER_KEY` | sane-core's keys (it signs sessions with them). |
| `OWNER_EMAIL` | The admin account: the Google account you sign in with. |
| `AUTH_GOOGLE_ID` / `AUTH_GOOGLE_SECRET` | Google OAuth client. Redirect URI `https://<site>/api/auth/callback/google`. |
| `POSTGRES_PASSWORD` | The production database password. |
| `OPENROUTESERVICE_API_KEY` | Optional: real driving routes. Seeds the app's `openrouteservice` Connection (encrypted by sane-core) on first start; after that admins replace the key at `/admin`. Without a key, the route check uses a straight line. |
| `OPENROUTESERVICE_URL` | Optional: openrouteservice's base address. Default `https://api.heigit.org/openrouteservice` (the old `api.openrouteservice.org` was shut down in Nov 2026); set it only for another host. |
| `RESEND_API_KEY` | Optional: email sign-in links (sane-core reads it under this name). Without it they're off in production. |
| `SIGNUP` | Optional: `open` (the default; anyone with a proved email) or `invite` (only invites, the owner and `ALLOWED_EMAILS`). |
| `ALLOWED_EMAILS` | Optional, with `SIGNUP=invite`: extra accounts allowed in without an invite. |

`AUTH_SECRET` is gone: sessions are sane-core's. The API maps these names onto
sane-core's own settings (`backend/app/sane_env.py`): `AUTH_URL` gives
`APP_BASE_URL` and `ALLOWED_ORIGINS`, `SIGNUP` the sign-up gate
(`SIGNUP_MODE=open`, or with `SIGNUP=invite` the allowlist from `OWNER_EMAIL` +
`ALLOWED_EMAILS`), `AUTH_GOOGLE_*` the Google client.
A sane-core name set on its own wins. Admins manage the invite list at `/admin`;
an invite lets that address sign up and join, and nothing is emailed. Service
keys are sane-core Connections owned by the app (`app:bugout`): the
openrouteservice key is seeded from its variable once, then lives encrypted in
the database, and admins see its health and replace it in `/admin`'s Service
keys section (see [`docs/SANE.md`](SANE.md)). Back up
`CONNECTIONS_MASTER_KEY`: without it a stored key can't be read.

### Deploy

Merging to `main` builds both images and pushes them to GHCR, tagged with the
commit SHA. Deploying is manual for now; the steps, and the one-time volume
check before the first deploy from the new layout, are in
[`deploy/README.md`](../deploy/README.md). The demo site's steps are in [`docs/DEMO.md`](DEMO.md).

## Project map

```
backend/                  Python API: all the logic
  app/domain/             pure domain logic + ports
  app/adapters/           SQL, Sane maps plugin (fire + evac), NWS, Nominatim, ORS, Resend
  app/api/                FastAPI /api/v1
  alembic/                Bugout's migration track (the bugout schema)
  tests/, eval/           tests, scored eval
frontend/                 Next.js screens and tests
deploy/                   compose files, Dockerfiles
scripts/                  dev, test, with-secrets
.env.example              secrets template
docs/                     features, screenshots, development, testing, Sane, demo, history, costs
charter/, .specify/       governance
```

Costs: declared in `backend/pyproject.toml` for Sane's costs plugin; see [`docs/Costs.md`](Costs.md). Built with AI coding agents; see [`docs/Built_With_AI.md`](Built_With_AI.md).
