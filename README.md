# Bugout

Personal wildfire + evacuation-zone map for the Spokane area. Anyone can open
the map and browse active fires, evacuation zones and alerts without an
account. Sign in to drop your own landmarks (home, rally points, people) and see
at a glance which evacuation zone each one is in, color-graded by level, plus a
driving-route "is the way out safe?" check.

**Live app: <https://bugout.report>. Demo: <https://demo.bugout.report>.**
Built on [Sane](https://sane.build) ([source](https://github.com/tortu-community/sane)).

> **Planning aid only, not an official alert tool.** For life-safety, rely on
> **Alert Spokane / CodeRed** and **Watch Duty**. Spokane's own evacuation map
> carries the same warning.

## See it running

**Live demo: <https://demo.bugout.report>.** Press **Enter as Admin**. It's
seeded with fictional people and places, and it resets itself every 6 hours.
The map opens on live data; **Simulate a fire** (top right) swaps in a made-up
"Demo Ridge Fire" placed around your home, spread by the wind and the lie of
the land, so you can see the zones and the route check at work. **Replay Aug 2026**
replays the real Old Trails Fire from NIFC's mapped perimeters on a sped-up
clock, with Bugout's own level rings around it.

Or run the same demo yourself in one command (Docker, no accounts or keys):

```bash
docker compose -f deploy/compose.yml -f deploy/compose.demo.yml up --build
# open http://localhost:3000 and press "Enter as Admin"
```

---

## How it's built

All of the logic is Python. The screens are a thin Next.js app.

- **Backend** ([`backend/`](backend)): FastAPI, SQLAlchemy 2
  (async), Alembic, Shapely, Python 3.12 with uv. A pure `domain/` (no web, SQL or
  HTTP imports) sits behind ports; `adapters/` implement them; `api/` serves
  `/api/v1`. Zone grading, landmarks, the route check, alerts, address lookup
  and the invite list all live here. Sign-in, sessions and user accounts are
  sane-core's (`/api/v1/auth/*`).
- **Screens** ([`frontend/`](frontend)): Next.js 15, React 19,
  Tailwind 4, Leaflet. They render and call the API; Next proxies `/api/*` to it.
- **On sane-core.** The API runs on sane-core: its tables in the `sane` schema,
  its sign-in, users, sessions and group invites. Members are Sane users in
  Bugout's group. See [`docs/SANE.md`](docs/SANE.md).
- **Maps on Sane.** The fire and evacuation layers, their colours and the
  route check's geometry run on Sane's maps plugin (`sane-plugin-maps`): it
  fetches and caches the feeds, and the screens read the layer styles and the
  zones of concern from the API. See [`docs/SANE.md`](docs/SANE.md).
- **Layout** follows the Sane App Dev Standard: one tree at the repo root, in
  the shape `sane init` writes (`backend/`, `frontend/`, `deploy/`, `scripts/`
  and a committed secrets template, `.env.example`). The API already runs on
  sane-core (above). Still Bugout's own: the domain logic and its routes
  (landmarks, zone grading, the route check, alerts, address lookup, admin)
  and the screens, which don't use Sane's UI package yet.

### What it does

- **Browse without an account:** `/map` and `/prepare` open for anyone. A
  visitor sees the public layers (active fire, evacuation zones and their
  levels, NWS alerts), the zone guide and the planning-aid warning; where their
  own places would be, the map asks them to sign in or create an account. The
  API answers those reads (`/api/v1/zones`, `/map-layers`, `/map-data`,
  `/alerts`) signed out, from server-side caches and with a per-visitor rate
  limit (`RATE_LIMIT_MAP_DATA`, `RATE_LIMIT_ALERTS`, default 60 a minute and
  1000 an hour). Everything personal stays signed-in only (below).
- **Sign-in** with Google or an emailed link (sane-core's). Sign-up is open
  (`SIGNUP=open`, the default): anyone whose email Google or the link proves
  gets an account and joins as a member; the owner is admin. `SIGNUP=invite`
  lets in only invited addresses and `ALLOWED_EMAILS`. Each
  person sees their own landmarks, plus any the admin shares. Landmarks, the
  address lookup and the route check (which call paid or rate-limited outside
  services) and `/admin` need a member's sign-in.
- **Landmarks** (`home`, `rally`, `person`, `place`), each graded by the zone it
  sits in: **green** Level 1 Ready, **yellow** Level 2 Set, **red** Level 3 Go,
  **slate** no active order. If the evacuation data can't be loaded, places show
  **amber "status unknown"**, never "no order": an outage isn't an all-clear.
- **Overlays:** active fire (NIFC WFIGS perimeters and incident points) and the
  official SREC evacuation zones (vector polygons, the data behind Spokane
  County's lookup map), with the age of the data shown and flagged when stale.
- **Safe-route check** between two landmarks along the driving route
  (OpenRouteService), flagging fire perimeters and Level 2/3 zones. If a hazard
  layer is down, the result says the check is incomplete instead of "clear".

The SREC service usually publishes zone polygons only while an order is active,
so an empty evacuation overlay with fire showing is expected, not a bug.

---

## Is it right? How it's checked

Every pull request runs [CI](.github/workflows/ci.yml):

- **Backend:** ruff (lint and format), pytest on Postgres, and the deploy
  step (`python -m app.cli db upgrade`) + `alembic check` on an empty
  Postgres, so a model change without a migration fails.
- **Screens:** type-check, ESLint, a production build, and browser smoke tests
  (Playwright) against demo mode: browsing the map signed out, sign-in, the
  Level 2 banner, the outage-reads-as-unknown banner, adding and deleting a
  place, and the sign-in link page.
- **Images:** both Docker images build.
- **Sane's shared gates** (copies of tortu-community/sane's reusable workflows,
  `.github/workflows/sane-*.yml`):
  - **Security:** gitleaks over the pull request's commits (`.gitleaks.toml`),
    Semgrep with the community rules plus Sane's XSS rules (`.semgrep/`),
    `pip-audit` and `pnpm audit` (high or critical). Also weekly, when
    gitleaks scans the whole history.
  - **Licences:** no GPL or AGPL dependency, Python or Node.
  - **Tenant isolation:** the tests marked `isolation` (`pytest -m isolation`):
    one group's landmarks never reach another group.
  - **Accessibility:** axe-core at WCAG 2.1 AA on the login, map (signed out
    and in), preparedness and admin screens, light and dark, in demo mode (`pnpm test:a11y`).
- **Publishing** (`publish.yml`, on main): Security again plus a Trivy scan of
  both images, failing on HIGH or CRITICAL vulnerabilities that have a fix,
  before the images are pushed.

### Geospatial eval

The grading core is scored against a labeled set of fictional cases in
[`backend/eval/cases.json`](backend/eval/cases.json): edges,
corners, overlapping zones, zones with holes, two-part zones, "All Clear" and
pre-plan codes, free-text level labels, and routes that cross, skirt or avoid
hazards. `uv run python eval/run.py` prints the table; CI fails below 100%.

<!-- eval:start -->
| Check | Cases | Passed |
|---|---:|---:|
| Zone for a place | 16 | 16 |
| Reading a zone's level | 18 | 18 |
| Is the way out safe? | 7 | 7 |
| **All** | **41** | **41** |
<!-- eval:end -->

---

## Develop

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with corepack
(pnpm), and Docker for the dev database.

```bash
scripts/dev.sh     # Postgres in Docker, API on :8000, screens on :3000
scripts/test.sh    # what CI runs; add --postgres and --e2e for more
```

Without a `.env`, `dev.sh` starts in demo mode. Copy
`.env.example` to `.env` to use real secrets (next section).

### Secrets

[`.env.example`](.env.example) lists every key, empty. Copy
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
keys section (see [`docs/SANE.md`](docs/SANE.md)). Back up
`CONNECTIONS_MASTER_KEY`: without it a stored key can't be read.

### Deploy

Merging to `main` builds both images and pushes them to GHCR, tagged with the
commit SHA. Deploying is manual for now; the steps, and the one-time volume
check before the first deploy from the new layout, are in
[`deploy/README.md`](deploy/README.md). The demo site's steps are in [`docs/DEMO.md`](docs/DEMO.md).

---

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
docs/                     SANE.md, DEMO.md, HISTORY.md, costs
charter/, .specify/       governance
```

Costs: declared in `backend/pyproject.toml` for Sane's costs plugin; see [`docs/Costs.md`](docs/Costs.md). Built with AI coding agents; see [`docs/Built_With_AI.md`](docs/Built_With_AI.md).
Licensed under [Apache-2.0](LICENSE). Credits for the open-source work and open data Bugout builds on: [`docs/PRIOR_ART.md`](docs/PRIOR_ART.md); licence texts in [`THIRD_PARTY_NOTICES`](THIRD_PARTY_NOTICES).
