# sane-core awareness

## Bugout runs on sane-core

The API is built by `sane_core.main.create_sane_app` (`backend/app/api/app.py`),
pinned to sane-core 1.1.0a1 (`backend/pyproject.toml`: the dependency, the git
tag in `[tool.uv.sources]` and `[tool.sane].sane_core_version`; bump all three
together). Bugout's own routers mount first through `extra_routers`, so its
`/api/v1/health` and sign-in routes answer where Sane has the same path. Its
users and sign-in stay its own until the next step moves them onto Sane's.
Sane runs only on Postgres, in dev, tests and the browser smoke tests too.

### Bugout's tables and migrations

Sane's tables live in the `sane` Postgres schema and Bugout's in the `bugout`
schema, in one database (Sane's docs/DATA_MODEL.md). Each schema has its own
Alembic track: Sane's ships inside sane-core, Bugout's is `backend/alembic/`
(its version table is `bugout.alembic_version`). One command runs both, Sane's
first, from `backend/`:

```bash
uv run python -m sane_core.cli db upgrade
```

The compose `migrate` service, `scripts/dev.sh`, the browser smoke tests and CI
all run that. `uv run alembic ...` in `backend/` works on Bugout's track alone
(`alembic check`, `alembic revision --autogenerate`).

- **Group link:** `landmarks.tenant_id` is a real foreign key to
  `sane.tenants.id` (Sane's `TenantScopedMixin`). Standalone Bugout is one
  group, slug `bugout` (`BUGOUT_GROUP`), made on first use by
  `adapters/sql/groups.py::ensure_group`.
- **Ids** are UUIDv7 strings (`sane_core.database.new_uuid`).
- **Old databases:** migration 0001 is a fresh baseline in the `bugout` schema.
  It refuses to run on a database that still has the pre-Sane tables in
  `public`, so a redeploy can't come up empty beside them: their rows move
  across with the import script first.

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
its uses in `ci.yml`, and the SSH mount in `deploy/Dockerfile.backend`. The
`[tool.uv.sources]` line keeps working as is.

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
| Feed adapter | `adapters/standalone/` | httpx | ORS key and Resend become managed Connections |
| HTTP | `api/` | FastAPI | routers mount under the plugin's prefix |

## Sane conventions already in place

- **Tenancy:** `landmarks` carries `tenant_id` (a foreign key to
  `sane.tenants`) + `persona_id`, with one composite index
  `ix_landmarks_tenant_id_persona_id`. Every read goes through Sane's
  `scope_to_tenant`. Rows outside the scope are absent (404), never 403.
  Standalone runs use Bugout's one group and the `default` persona;
  `api/deps.py::tenant_scope` is the only place that decides, and it becomes
  `get_tenant_scope` once members are Sane users.
- **Users and invites are not tenant-scoped**, as Sane's `users` isn't.
  Bugout's own visibility rule (your landmarks plus shared ones) sits on top of
  the tenant scope.
- **Tables:** `String(36)` UUIDv7 ids, timezone-aware `created_at`/`updated_at`
  (Sane's mixins), Sane's constraint naming convention, plain-text enums with
  CHECK constraints.
- **Errors:** `{error, message, hint?, trace_id}` with Sane's slugs
  (`not_authenticated` 401, `not_allowed` 403, `not_found` 404,
  `validation_error` 422, `upstream_error` 502).
- **Auth:** opaque `secrets.token_hex(32)` session token in an httpOnly
  `sane_session` cookie, only its SHA-256 stored (`auth_sessions`); single-use
  hashed magic-link tokens (`magic_link_tokens`). Google OAuth via Authlib.
- **API:** everything under `/api/v1`, health at `/api/v1/health`.
- **Plugin manifest:** `domain/catalog.py::MANIFEST` mirrors `PluginManifest`.

The table conventions now come from sane-core itself. The error envelope and
session conventions were copied before sane-core was a dependency (see
`backend/NOTICE`); they move onto Sane's own code with sign-in.

## Where this differs from Sane today

- **Settings names** are unprefixed (`DATABASE_URL`, `AUTH_GOOGLE_ID`, …) so the
  existing `.env` keeps working. Sane would prefix app settings.
- **Layout:** none now. The repo is one tree at its root, laid out the way
  `sane init` lays out a Sane app (`backend/app/`, `frontend/`, `deploy/`,
  `scripts/`).
- **Users, invites and sessions** are Bugout's own tables (`bugout.users`,
  `bugout.invites`, `bugout.auth_sessions`, `bugout.magic_link_tokens`) until
  sign-in moves onto Sane's.
- **Map layers** are served from Bugout's own routes (`/api/v1/map-layers`,
  `/api/v1/map-data`), not the maps plugin's `/api/v1/plugins/maps/*`: those
  need a Sane sign-in, which Bugout moves onto in the sign-in step.

## Maps: the fire and evacuation layers on Sane's maps plugin

Bugout installs `sane-plugin-maps` 0.1.0 from the same Sane release tag as
sane-core (`backend/pyproject.toml`: the dependency, its `[tool.uv.sources]`
line, and the pin in `[tool.sane.plugins]`, which is what makes Sane's plugin
host load it; bump all three together). `SANE_PLUGINS_DISABLED=maps` would
switch the plugin's own routes off, but Bugout's layers still need the package.

`adapters/sane/maps.py` registers three layers at startup: `evac-zones` (the
SREC ArcGIS layer), `fire-perimeters` and `fire-locations` (NIFC WFIGS, limited
to the Spokane box), or, in the demo, the made-up fire as inline layers. The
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
   session and `TenantScopedMixin`, the router key and mail from Connections.
   Then drop the `adapters/standalone/` pieces that Sane replaces.
4. Mount the routers from `api/v1/` in the Sane app, taking the scope from
   `get_tenant_scope` and the user from Sane's `CurrentUser`.
5. Turn `domain/views.py` output into page-view blocks, or keep the React screens.
