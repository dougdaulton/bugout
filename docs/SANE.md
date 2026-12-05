# sane-core awareness

## Bugout runs on sane-core

The API is built by `sane_core.main.create_sane_app` (`backend/app/api/app.py`),
pinned to sane-core 1.1.0a3 (`backend/pyproject.toml`: the dependency, the git
tag in `[tool.uv.sources]` and `[tool.sane].sane_core_version`; bump all three
together). Bugout's own routers mount first through `extra_routers`, so its
`/api/v1/health` answers where Sane has the same path. Sign-in, sessions, users
and invites are Sane's (below). Sane runs only on Postgres, in dev, tests and
the browser smoke tests too.

### Sign-in and members are Sane's

- **Accounts and sessions:** a person is a `sane.users` row; the session is
  Sane's `sane_session` cookie, its hash in `sane.sessions`. The screens call
  Sane's routes: `GET /api/v1/auth/providers`, `GET /api/v1/auth/me`,
  `POST /api/v1/auth/logout` (204), Google through
  `/api/v1/auth/oauth/google/authorize`, the emailed link through
  `POST /api/v1/auth/magic-link/request` and `/verify` (the email opens
  `/auth/verify?token=`, whose button posts the token), and on a demo site the
  one-click `POST /api/v1/auth/demo`.
- **Members:** a member is a Sane user with an approved membership in Bugout's
  group (`sane.memberships`); Sane's role there, `admin` or `member`, is the
  Bugout role. `api/deps.py::current_member` takes Sane's user
  (`get_current_user`) and the membership; the tenant scope is that group.
  `GET /api/v1/membership` gives the screens the role. A signed-in account that
  isn't a member gets 403 `not_a_member`.
- **Joining:** on a first visit with a proved email, an account joins Bugout's
  group when its address holds an open invite (with the invite's role), or is
  `OWNER_EMAIL` (as admin), or, with open sign-up (`SIGNUP=open`, the default),
  as a member; with `SIGNUP=invite`, only if it is on `ALLOWED_EMAILS`. Only a
  proved email joins: Google refuses an unverified one, the emailed link proves
  the inbox, and passwords are off. Someone removed from the group needs a new
  invite, open sign-up or not; the owner can always come back.
- **Invites** are Sane group invites (`sane.invites`) made by Bugout's
  `/api/v1/admin` routes over Sane's `create_invite`/`revoke_invite`, valid 365
  days (`INVITE_TTL_DAYS`). Nothing is emailed: Sane's sign-up gate lets an
  invited address make an account, and Bugout claims the invite on that first
  visit by the proved email, not the token. Sane's own
  `/api/v1/groups/{id}/invites` routes would also work, but there
  `members.invite` is an admin permission that needs two-step sign-in in
  production; Bugout's admin routes don't ask for it (yet).
- **Google's redirect URI is unchanged:** Bugout points Sane's callback path at
  `/api/auth/callback/{provider}` (`OAUTH_CALLBACK_PATH`; empty restores Sane's
  `/api/v1/auth/oauth/{provider}/callback`) and mounts Sane's callback there.
- **Demo:** Sane's demo mode, whole. Sane's demo seed makes the demo group and
  its first three users (`demo@example.com` is the admin and the one-click
  sign-in); Bugout's seeder (`adapters/sql/demo_seed.py`, registered with
  Sane and named in `JOBS_MODULES`) names them, adds three more members (marked
  as demo data), their landmarks and two invites, and its `wipe` removes the
  landmarks before Sane deletes the group. The deploy step seeds (`python -m
  app.cli demo seed`, the demo's `migrate` service); Sane's job worker
  (`python -m app.cli jobs worker`, the demo's `worker` service) resets on
  `DEMO_RESET_CRON` (`sane:demo_reset`); Sane's guards decide when a reset may
  run (`DEMO`, and `DEMO_ALLOW_PRODUCTION_RESET` with `ENV=production`). In
  demo mode Bugout's group is the one Sane's seed marked (`demo_marks`), and
  before the first seed Bugout's routes answer Sane's `demo_not_seeded` (503).
  The screens show Sane's reset interval (`demo` on `/auth/providers`). Only
  the made-up "Demo Ridge Fire" is Bugout's own.
- **Profile pictures (from 1.1.0a3) are Sane's, and not in the screens yet.**
  Sane serves `/api/v1/auth/me/picture` and its migration adds two nullable
  columns to `sane.users` (the `migrate` service runs it). Bugout's screens
  don't offer an upload, and Bugout sets no media store, so a picture sent to
  the API lands in `/app/data/media` inside the backend container and is lost
  on the next deploy. Give `MEDIA_STORE_DIR` a volume before the screens show
  pictures. HEIC needs `sane-core[heic]`, which Bugout doesn't install.
- **Security headers:** Sane 1.1.0a3's screen headers (a nonce
  Content-Security-Policy and the rest) come from `@tortu-ai/sane-ui/security`,
  which Bugout's screens don't use yet (the package isn't on npm), so the bump
  changes no header on Bugout's pages. When they adopt it, `csp.extend` needs
  the map tile host (`MAPS_TILE_URL`, OpenStreetMap by default); the hazard
  and evacuation feeds are fetched by the backend, not the browser.

### Settings: Bugout's names, Sane's settings

Bugout keeps its setting names; `backend/app/sane_env.py` fills Sane's from
them when the `app` package is imported, only where the Sane name is unset (so
a Sane name set on its own wins). Run Sane's CLI as `python -m app.cli` so it
reads the same names.

| Bugout | sane-core |
|---|---|
| `AUTH_URL` (its origin) | `APP_BASE_URL`, `ALLOWED_ORIGINS` |
| `AUTH_GOOGLE_ID` / `AUTH_GOOGLE_SECRET` | `AUTH_GOOGLE_CLIENT_ID` / `_SECRET`; `AUTH_GOOGLE_ENABLED` when both are set and not `DEMO` |
| `RESEND_API_KEY` | `AUTH_MAGIC_LINK_ENABLED`, `MAGIC_LINK_PROVIDER=resend` (Sane reads the key itself, same name); without it the link is logged (`console`) outside production and off in production |
| `OPENROUTESERVICE_API_KEY` | seeds the `openrouteservice` Connection on first start (below) |
| `SIGNUP` (`open` by default) | `SIGNUP_MODE=open` |
| `SIGNUP=invite` with `OWNER_EMAIL`, `ALLOWED_EMAILS` | `SIGNUP_MODE=allowlist`, `SIGNUP_ALLOWED_EMAILS`; with neither, `SIGNUP_MODE=invite_only` |
| (fixed) | `AUTH_PASSWORD_ENABLED=false`, `AUTH_MICROSOFT_ENABLED=false`, `SESSION_EXPIRE_HOURS=720`, `EMAIL_FROM`, `JOBS_MODULES`, `APP_ID=bugout` |

`AUTH_SECRET` is gone. Sane's own `SECRET_KEY` and `CONNECTIONS_MASTER_KEY`
stay required.

### Service keys are Sane Connections

Bugout's key for an outside service lives in Sane's Connections store
(`sane.connections`), encrypted with `CONNECTIONS_MASTER_KEY`, owned by the
app itself: owner `app:bugout` (Sane's `APP_ID`, which `sane_env.py` sets to
`bugout`). Code: `backend/app/adapters/sql/connections.py`.

- **The openrouteservice key** (driving routes) is a `custom-api-key`
  Connection named `openrouteservice`, the name the plugin manifest already
  declares (`domain/catalog.py`). sane-core 1.1.0a2 has no openrouteservice
  type: `custom-api-key` is its type for any single-secret API key, and the
  `api-key-connect` plugin (`plugins/api-key-connect` at `core/v1.1.0a2`) is
  still a README-only stub. When it ships per-provider types, the Connection
  can move to one.
- **Read at call time.** The router (`adapters/standalone/feeds.py`) asks for
  the key on every route check, so a key replaced at `/admin` is used on the
  next check, with no restart. It records the Connection's health the way
  `sane_core.email` does: `ok` after a route, `failed` when the service
  refuses the key (401/403), and `last_used_at`. No key, an unreadable one or
  no database: a straight line, as before.
- **Where it calls:** `https://api.heigit.org/openrouteservice/v2/directions/...`
  (`OPENROUTESERVICE_URL` is the base, without `/v2`). HeiGIT took over
  openrouteservice and shut down `api.openrouteservice.org` in Nov 2026;
  existing keys work on the new host unchanged, and keys are managed at
  account.heigit.org.
- **Bootstrap: seeded on startup.** When `OPENROUTESERVICE_API_KEY` is set and
  there is no `openrouteservice` Connection yet, the API creates it as it
  starts (audited as Sane itself). After that the Connection is the key and
  the variable is not read: a restart never overwrites a key changed at
  `/admin`, and the log says so when the variable holds a different key.
  Two workers starting at once are safe (the Connection's name is unique). A
  seed that fails (database down) is logged and the API starts anyway; the
  next start tries again.
- **Admins see and replace keys** in the Service keys section of `/admin`
  (`GET /api/v1/admin/connections`, `PUT /api/v1/admin/connections/{name}`
  with `{"apiKey": ...}`). It lists every Connection the app owns, with its
  type, health and last use, never the key; replacing one goes through Sane's
  `update_connection` (audited as the admin, and it revokes delegated tokens).
  Sane's own `/api/v1/connections` routes and its `/connections` page manage
  the signed-in user's Connections only; sane-core 1.1.0a2 has no route or
  page for the app's, so Bugout's admin routes stand in, as they do for
  invites.

### Mail

Bugout sends no mail of its own: the one email is Sane's sign-in link.

- **Sign-in mail is Sane's and reads settings, not a Connection.** In
  sane-core 1.1.0a2 the magic link goes through `sane_core.auth.email`
  (`MAGIC_LINK_PROVIDER`), which reads `RESEND_API_KEY` and `EMAIL_FROM`
  from Sane's settings. `RESEND_API_KEY` is Sane's own setting name, so it
  already reaches Sane as is; `sane_env.py` only turns the sign-in link on
  and picks `resend` when it is set (table above). `sane_core.email`'s own
  docstring says so: "Sign-in mail (magic links, invites) still goes through
  `sane_core.auth.email` and its `MAGIC_LINK_PROVIDER` settings."
- **Sane's email send over a Connection** (`sane_core.email.send_email`) is
  for an app's own mail: it sends through the app's `smtp` or `resend`
  Connection (owner `app:<APP_ID>`, credentials `api_key` + `from_address`
  for Resend) or `EMAIL_BACKEND=console`. Bugout has nothing to send through
  it yet, so no `resend` Connection is seeded: one would sit beside
  `RESEND_API_KEY` without changing the sign-in mail, and replacing it at
  `/admin` would look like it did. When Bugout gets mail of its own (fire
  alerts), it calls `send_email` and seeds a `resend` Connection from
  `RESEND_API_KEY` and `EMAIL_FROM` the way the openrouteservice key is
  seeded; `APP_ID` is already set for it. When Sane's sign-in mail moves onto
  the app's email Connection, `RESEND_API_KEY` becomes a seed only, like
  `OPENROUTESERVICE_API_KEY`.

### Bugout's tables and migrations

Sane's tables live in the `sane` Postgres schema and Bugout's in the `bugout`
schema, in one database (Sane's docs/DATA_MODEL.md). Each schema has its own
Alembic track: Sane's ships inside sane-core, Bugout's is `backend/alembic/`
(its version table is `bugout.alembic_version`). One command runs both, Sane's
first, from `backend/`:

```bash
uv run python -m app.cli db upgrade
```

The compose `migrate` service, `scripts/dev.sh`, the browser smoke tests and CI
all run that (on a demo, `migrate`, `dev.sh` and the smoke tests then run
`demo seed`). `uv run alembic ...` in `backend/` works on Bugout's track alone
(`alembic check`, `alembic revision --autogenerate`).

- **Group link:** `landmarks.tenant_id` is a real foreign key to
  `sane.tenants.id` (Sane's `TenantScopedMixin`). Standalone Bugout is one
  group, slug `bugout` (`BUGOUT_GROUP`), made on first use by
  `adapters/sql/groups.py::ensure_group`.
- **Ids** are UUIDv7 strings (`sane_core.database.new_uuid`).
- **People link:** `landmarks.user_id` is a real foreign key to
  `sane.users.id` (migration 0002, which drops Bugout's own `users`, `invites`,
  `auth_sessions` and `magic_link_tokens`).
- **Old databases:** migration 0001 is a fresh baseline in the `bugout` schema.
  A database from before Sane keeps Bugout's tables in `public`, and it isn't
  upgraded in place: Sane's own track creates `users`, `sessions`, `invites`
  and `magic_link_tokens` in `public` before moving them into `sane`, so it
  can't run beside the old tables. `python -m app.cli db upgrade` stops on such
  a database with a pointer to the import (and 0001 refuses it too, so a
  redeploy can't come up empty beside the old tables). Instead, upgrade a new,
  empty database and bring the old rows into it from a separate copy of the
  old one:

  ```bash
  uv run python -m app.cli import-legacy --from-url <old database>            # dry run
  uv run python -m app.cli import-legacy --from-url <old database> --apply
  ```

  It maps the old `users` to `sane.users` (email, `name` as `display_name`,
  `email_verified` as `email_verified_at`; an email that already has a Sane
  user reuses it) with an approved membership in the `bugout` group that keeps
  each user's old role (`admin` or `member`), each open invite to a
  `sane.invites` row for that group (role `member`, a fresh token hash, 365
  days; Bugout's own invites never expired, so every unclaimed one is open),
  and the landmarks to `bugout.landmarks` in the group and persona, with new
  UUIDv7 ids, the new user ids and their old `created_at` and `updated_at`.
  Users and invites go through sane-core's own functions (`create_user`,
  `update_profile`, `create_invite`), and memberships through Sane's
  `Membership` model the way the app adds members. Old sessions, sign-in
  links and Auth.js account links aren't carried: everyone signs in again.
  It writes in one transaction, ends with a Sane audit event
  (`bugout.legacy_import`) that makes a second run do nothing, and only reads
  the old database. The runbook, including the cutover order and the SQL that
  removes the old tables afterwards, is [`Import_Legacy.md`](Import_Legacy.md).

### Costs, through Sane's costs plugin

Bugout declares its fixed costs in `backend/pyproject.toml`
(`[[tool.sane.costs.fixed]]`) for Sane's optional costs plugin,
`sane-plugin-costs` 0.1.0. It installs from the same Sane release tag as
sane-core (`[tool.uv.sources]`, subdirectory `plugins/costs`) and is pinned in
`[tool.sane.plugins]`, the only plugins the host loads; bump the dependency and
the pin together. The plugin serves the declaration at
`GET /api/v1/plugins/costs` to an app-owned service key with `costs.read`, one
key per reading service. `SANE_PLUGINS_DISABLED=costs` switches it off. A bad
declaration fails the plugin at startup (the app still boots), so
`tests/test_costs.py` checks the real file. See [`Costs.md`](Costs.md).

### Installing sane-core while tortu-ai/sane is private

uv installs sane-core from the Sane repo at its release tag. The repo is
private, so:

- **CI** uses a read-only deploy key on tortu-ai/sane ("bugout CI
  (read-only)"), stored here as the Actions secret `SANE_DEPLOY_KEY`, through
  `.github/actions/sane-access`. Pull requests without repo secrets (forks,
  Dependabot) can't install it.
- **Image builds** fetch it over SSH: `docker build --ssh default` (compose
  passes your ssh-agent), with a key that can read tortu-ai/sane.
- **Local dev** needs git access to tortu-ai/sane, as for any private repo.

When tortu-ai/sane goes public, delete the deploy key on sane, the
SANE_DEPLOY_KEY secret on bugout, and this step: the `sane-access` action and
its uses in `ci.yml`, `publish.yml` and the `sane-*.yml` workflows, and the SSH
mount in `deploy/Dockerfile.backend`. The `[tool.uv.sources]` line keeps
working as is. The `sane-*.yml` workflows are copies of Sane's shared CI
(a private repo under another owner can't share reusable workflows with
Bugout); each then becomes a one-line `uses: tortu-ai/sane/...` call.

All of Bugout's logic is in a Python backend (`backend/`) built the way a Sane
plugin is built, so moving onto sane-core means swapping adapters, not
rewriting logic. The Next.js screens only call the API.

## Layout (the one tree `sane init` writes)

| Layer | Path | Imports | At migration |
|---|---|---|---|
| Domain logic | `backend/app/domain/` | stdlib + shapely only | stays as it is |
| Ports | `domain/ports.py` | domain | unchanged; Sane adapters implement them |
| View models | `domain/views.py` | domain | feed Sane page blocks instead of React props |
| SQL adapter | `adapters/sql/` | SQLAlchemy + sane-core | tables in the `bugout` schema, on Sane's mixins |
| Maps adapter | `adapters/sane/maps.py` | sane-plugin-maps | done: fire and evac layers on Sane's maps plugin |
| Feed adapter | `adapters/standalone/` | httpx | stays; the ORS key is already a Connection (`adapters/sql/connections.py`), sign-in mail is Sane's |
| HTTP | `api/` | FastAPI | routers mount under the plugin's prefix |

## Sane conventions already in place

- **Tenancy:** `landmarks` carries `tenant_id` (a foreign key to
  `sane.tenants`) + `persona_id`, with one composite index
  `ix_landmarks_tenant_id_persona_id`. Every read goes through Sane's
  `scope_to_tenant`. Rows outside the scope are absent (404), never 403.
  Standalone runs use Bugout's one group and the `default` persona;
  `api/deps.py::tenant_scope` is the only place that decides: the group of the
  member's Sane membership. (Sane's `get_tenant_scope` needs its tenancy
  middleware and persona rows, which Bugout's one group doesn't use.)
- Bugout's own visibility rule (your landmarks plus shared ones) sits on top of
  the tenant scope.
- **Tables:** `String(36)` UUIDv7 ids, timezone-aware `created_at`/`updated_at`
  (Sane's mixins), Sane's constraint naming convention, plain-text enums with
  CHECK constraints.
- **Errors:** `{error, message, hint?, trace_id}` with Sane's slugs
  (`not_authenticated` 401, `not_allowed` 403, `not_found` 404,
  `validation_error` 422, `upstream_error` 502).
- **Auth:** Sane's own (above).
- **API:** everything under `/api/v1`, health at `/api/v1/health`.
- **Plugin manifest:** `domain/catalog.py::MANIFEST` mirrors `PluginManifest`.

The table conventions and sign-in now come from sane-core itself. The error
envelope was copied before sane-core was a dependency (see `backend/NOTICE`).

## Where this differs from Sane today

- **Settings names** are Bugout's (`AUTH_GOOGLE_ID`, `OWNER_EMAIL`, …), mapped
  onto Sane's (above), so the existing `.env` and 1Password fields keep working.
- **Layout:** none now. The repo is one tree at its root, laid out the way
  `sane init` lays out a Sane app (`backend/app/`, `frontend/`, `deploy/`,
  `scripts/`).
- **Admin routes** are Bugout's (`/api/v1/admin`), over Sane's group service
  functions, rather than Sane's `/api/v1/groups` routes (no two-step check),
  and over Sane's connection service functions for the app's own
  Connections, which Sane has no routes for.
- **Map layers** are served from Bugout's own routes (`/api/v1/map-layers`,
  `/api/v1/map-data`), not the maps plugin's `/api/v1/plugins/maps/*`: Bugout's
  add the evac level, and answer without a sign-in (the plugin's own routes
  need one).
- **Public reads.** Bugout's map is open to visitors: `/api/v1/zones`,
  `/map-layers`, `/map-data` and `/alerts` take no session and read nothing
  about a group or a person (they never look up Bugout's group), so a visitor
  needs no account and no membership. `/map-data` reads the maps plugin's
  per-layer cache; `/alerts` goes through `CachedAlertFeed`
  (`adapters/standalone/feeds.py`: the point rounded to about 100 m, kept
  `FEED_CACHE_SECONDS`, a failure kept 10 s, one upstream call for concurrent
  misses). Both are limited per visitor with Sane's rate limiter
  (`hit_rate_limit` by `client_ip`, scopes `bugout.map_data` and
  `bugout.alerts`), at Bugout's settings `RATE_LIMIT_MAP_DATA` and
  `RATE_LIMIT_ALERTS` (default `60/minute;1000/hour`), since Sane has no
  setting of its own for them; a 429 is Sane's `rate_limited` envelope with
  `Retry-After`. The zones list and layer styles are fixed and are fetched by
  the screens' server, so they carry no limit (one limit there would count the
  screens' server, not each visitor). The client IP is right only when Sane
  believes the proxies in front of it: `deploy/compose.yml` sets
  `TRUSTED_PROXIES` to the private ranges, since the API is reachable only
  from the compose network. Landmarks, `/geocode` and `/route-danger` (which
  call Nominatim and openrouteservice) and `/admin` stay members only.

## Maps: the fire and evacuation layers on Sane's maps plugin

Bugout installs `sane-plugin-maps` 0.1.0 from the same Sane release tag as
sane-core (`backend/pyproject.toml`: the dependency, its `[tool.uv.sources]`
line, and the pin in `[tool.sane.plugins]`, which is what makes Sane's plugin
host load it; bump all three together). `SANE_PLUGINS_DISABLED=maps` would
switch the plugin's own routes off, but Bugout's layers still need the package.

`adapters/sane/maps.py` registers three layers at startup: `evac-zones` (the
SREC ArcGIS layer), `fire-perimeters` and `fire-locations` (NIFC WFIGS, limited
to the Spokane box). The demo's made-up fire is not one of them: it is placed
per visitor (`domain/simulation.py`), shaped by the wind and the ground
(`domain/firesim.py`, on heights from `adapters/standalone/terrain.py`), and
read only in the Simulate view. The
plugin fetches each feed through sane-core's outbound URL guard, caches it per
layer (`FEED_CACHE_SECONDS`, default 60), and keeps serving the last good copy
when a fetch fails. `MapsHazardFeed` implements the domain's `HazardFeed` and
`RouteCheck` ports on that cache: the safe-route check runs on the plugin's
indexed `route_check`, and the domain only decides what a crossing means
(Level 2/3 zones and any fire perimeter count). The domain keeps its own
geometry for the labelled eval and for test doubles (`FeedRouteCheck`).

The zone colours (Level 1 green, 2 yellow, 3 red) are the evac layer's style
and legend, set once in `domain/catalog.py`; the screens read them, the base
map tiles (`MAPS_TILE_URL`) and the zones of concern from
`/api/v1/map-layers` and `/api/v1/zones`. Each list now exists once.

What the plugin doesn't cover yet, kept in Bugout's adapter:

- **No per-layer transform.** The evac level and name are worked out by the
  domain (`geo.annotate_evac`) on the way out of the cache, so the plugin's own
  GeoJSON route serves the raw feed, without `__level`.
- **No spatial filter on `ArcGISSource`.** The fire layers read a prebuilt
  ArcGIS query URL with the Spokane box as a `GeoJSONUrlSource`, so they aren't
  paged (the box keeps them small).
- **No staleness limit.** The plugin serves the last good copy for as long as
  fetches fail; Bugout treats a layer as unreadable once its fetches have
  failed for 15 minutes, so an old copy is never graded as current.
- **No public index accessor.** The route check uses the cache entry's
  per-fetch `index` slot, as the plugin's own routes do.
- **No stroke colour** in `StyleHints`, and **no frontend package**: the
  screens keep Leaflet and turn the style hints into Leaflet options
  (`frontend/lib/maps/style.ts`) instead of using the plugin's `<MapView>`.
- **No app User-Agent** for feed requests: the plugin sends its own.

## What a migration looks like

It is one short-lived pull request, in this repo:

1. Tag the last prototype commit `proto-final`, so the standalone build stays
   one checkout away.
2. Scaffold a fresh app with `sane init` in a scratch folder (it never writes
   into a non-empty one) and copy in what Bugout lacks: the sane-core pin,
   `create_sane_app()` in `backend/app/main.py`, and its config and deploy
   files. `backend/app/domain/` stays as it is.
3. Write Sane adapters for the ports beside the old ones: repositories on Sane's
   session and `TenantScopedMixin` (the router key already comes from a
   Connection, and mail is Sane's).
   Then drop the `adapters/standalone/` pieces that Sane replaces.
4. Mount the routers from `api/v1/` in the Sane app (done: the user is already
   Sane's; the scope can move to `get_tenant_scope` with Sane's tenancy
   middleware).
5. Turn `domain/views.py` output into page-view blocks, or keep the React screens.
