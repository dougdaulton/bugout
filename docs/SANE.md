# sane-core awareness

All of Bugout's logic is in a Python backend (`backend/`) built the way a Sane
plugin is built, so moving onto sane-core means swapping adapters, not
rewriting logic. The Next.js screens only call the API.

## Layout (the one tree `sane init` writes)

| Layer | Path | Imports | At migration |
|---|---|---|---|
| Domain logic | `backend/app/domain/` | stdlib + shapely only | stays as it is |
| Ports | `domain/ports.py` | domain | unchanged; Sane adapters implement them |
| View models | `domain/views.py` | domain | feed Sane page blocks instead of React props |
| SQL adapter | `adapters/sql/` | SQLAlchemy | tables move to the plugin's models on `sane_core.database.Base` |
| Feed adapter | `adapters/standalone/` | httpx | ORS key and Resend become managed Connections |
| HTTP | `api/` | FastAPI | routers mount under the plugin's prefix |

## Sane conventions already in place

- **Tenancy:** `landmarks` carries `tenant_id` + `persona_id` (`String(100)`, one
  composite index `ix_landmarks_tenant_id_persona_id`). Every read goes through
  one function, `adapters/sql/base.py::scoped()` (Sane's `scope_to_tenant`).
  Rows outside the scope are absent (404), never 403. Standalone runs use
  `local` / `default`; `api/deps.py::tenant_scope` is the only place that
  decides, and under Sane it becomes `get_tenant_scope`.
- **Users and invites are not tenant-scoped**, as Sane's `users` isn't.
  Bugout's own visibility rule (your landmarks plus shared ones) sits on top of
  the tenant scope.
- **Tables:** `String(36)` UUID ids, timezone-aware `created_at`/`updated_at`,
  Sane's constraint naming convention, plain-text enums with CHECK constraints.
- **Errors:** `{error, message, hint?, trace_id}` with Sane's slugs
  (`not_authenticated` 401, `not_allowed` 403, `not_found` 404,
  `validation_error` 422, `upstream_error` 502).
- **Auth:** opaque `secrets.token_hex(32)` session token in an httpOnly
  `sane_session` cookie, only its SHA-256 stored (`auth_sessions`); single-use
  hashed magic-link tokens (`magic_link_tokens`). Google OAuth via Authlib.
- **API:** everything under `/api/v1`, health at `/api/v1/health`.
- **Plugin manifest:** `domain/catalog.py::MANIFEST` mirrors `PluginManifest`.

The conventions are copied, not imported, because Sane is private; see
`backend/NOTICE`.

## Where this differs from Sane today

- **Settings names** are unprefixed (`DATABASE_URL`, `AUTH_GOOGLE_ID`, …) so the
  existing `.env` keeps working. Sane would prefix app settings.
- **Layout:** none now. The repo is one tree at its root, laid out the way
  `sane init` lays out a Sane app (`backend/app/`, `frontend/`, `deploy/`,
  `scripts/`).
- **Old Auth.js tables** (`accounts`, `sessions`, `verification_tokens`) are left
  in place, unused, and excluded from `alembic check`. Ids are `varchar(36)`, as
  in Sane (migration 0003).
- **Zones of concern** are listed twice: `domain/catalog.py` (seeder) and
  `lib/hazards/zones.ts` (zone picker).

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
