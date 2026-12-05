# Deploying Bugout

Bugout deploys by hand until anyone besides Doug uses it (Sane App Dev
Standard, section 8). These are the same steps the shared deploy workflow will
run later: pull, migrate, up, health check.

Merging to `main` makes CI publish both images to GHCR, tagged with the merge
commit's SHA. The droplet pulls them; it doesn't build.

- **First time from this layout?** Do [the cutover](#first-deploy-from-this-layout-the-cutover)
  once. It moves production off the old Next.js stack and onto the Python
  backend, and rebuilds the demo.
- **Every deploy after that:** [Each deploy](#each-deploy).

All commands run on the server (the droplet). It still runs Traefik, so every command
below includes `compose.traefik.yml` (production) or `compose.demo-traefik.yml`
(demo). When it moves to the shared Caddy, drop those files and use
`compose.demo-edge.yml` for the demo.

DNS (Cloudflare, DNS only, grey cloud): `bugout.report` points at the
droplet, and `www.bugout.report` points at the same place (a CNAME to
`bugout.report` is fine). Both need to be there before production starts,
or the certificate for the missing one fails; a proxied (orange cloud) `www`
breaks the certificate check. `www.bugout.report` answers with a permanent
redirect to `https://bugout.report`, path kept.

## First deploy from this layout: the cutover

### 1. Before you pull: note what's running

The old stack's compose files disappear from `main` when this merges, so look
at it first.

```bash
docker ps --format '{{.Names}}\t{{.Label "com.docker.compose.project"}}\t{{.Status}}'
```

The old production stack had three containers (web, database and backup), and
the demo was project `bugout-demo` (`bugout-demo-web-1`, `bugout-demo-db-1`).
Use the names you see; the steps below say `<old-web>`, `<old-db>` and
`<old-backup>`.

Note the old database's role, database name and volume:

```bash
docker exec <old-db> printenv POSTGRES_USER POSTGRES_DB
docker inspect <old-db> --format '{{range .Mounts}}{{.Name}}{{end}}'
```

The old default was `firetracker` for both, unless its `.env` changed them. Also
note the old `SITE_ADDRESS` from that stack's `.env`, if it isn't `bugout.report`.

### 2. Back up the database

```bash
docker exec <old-db> sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  | gzip > ~/bugout-pre-cutover-$(date +%F).sql.gz
ls -l ~/bugout-pre-cutover-*.sql.gz   # should be more than a few hundred bytes
```

### 3. Pull the code

```bash
cd <the bugout checkout>
git checkout main && git pull
```

### 4. Secrets: `.env` at the checkout's root

```bash
cp .env.example .env && chmod 600 .env
```

In `.env` set `SECRETS_PROVIDER=1password`, `APP_ENV=prod` and `OP_VAULT=<vault
ID>` (from `op vault list`), and leave every key empty. Each is fetched from
1Password when a command starts, from one item, `bugout-prod`. Each key is a
field in it, labelled with the key's exact name; sections are headings only.

| Field label in `bugout-prod` | Where its value comes from |
|---|---|
| `SECRET_KEY`, `CONNECTIONS_MASTER_KEY` | New: generate each as `.env.example` says. |
| `POSTGRES_PASSWORD` | New: `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`. |
| `OWNER_EMAIL` | The owner's Google account. |
| `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET` | The existing Google OAuth client. |
| optional: `OPENROUTESERVICE_API_KEY`, `RESEND_API_KEY`, `ALLOWED_EMAILS`, `CONTACT_EMAIL` | Skipped when the item has no field with that label. |

Check that every reference resolves, without printing a value:
`scripts/with-secrets.sh true` (it stops and names any missing field).

- `POSTGRES_PASSWORD` is the new database's own: step 7 starts `bugout_pgdata`
  empty, so the password set here is the one it keeps. It opens Bugout's
  database only.
- The Google OAuth client is the existing one. The callback path is unchanged
  (`/api/auth/callback/google`), so nothing changes in Google's console as long
  as the site address is the same.
- `AUTH_SECRET` is no longer used (sessions are sane-core's); leave it out.
- `OPENROUTESERVICE_API_KEY` only seeds the app's `openrouteservice`
  Connection on the first start after this release; from then on the key is
  the Connection in the database (encrypted with `CONNECTIONS_MASTER_KEY`),
  and rotating it means replacing it at `/admin` (Service keys), not editing
  the 1Password field. Keep the field as the seed for a fresh database.
- The server needs the `op` CLI and a read-only service account token in
  `OP_SERVICE_ACCOUNT_TOKEN` (root-owned, mode 600, outside the repo).

Without 1Password, keep `SECRETS_PROVIDER=env` and write the values into `.env`
instead.

### 5. Settings that aren't secret: `deploy/.env`

Compose reads this file on its own; it's git-ignored. Use the values from step 1:

```bash
cat > deploy/.env <<'EOF'
SITE_ADDRESS=bugout.report
PGDATA_VOLUME=bugout_pgdata
POSTGRES_USER=firetracker
POSTGRES_DB=firetracker
EOF
```

`PGDATA_VOLUME` names the volume production's Postgres uses. Step 7 starts
`bugout_pgdata` empty and imports the old data into it from a final dump, and
leaves the old volume untouched, so you can roll back. Keep `POSTGRES_USER`
and `POSTGRES_DB` at the old values: the dump names that role as the owner of
its tables. (The old volume itself can't be used: Sane's tables can't be made
beside the old ones.)

### 6. GHCR access and the images

If the GHCR packages are private, log in once with a token that can read
packages: `docker login ghcr.io -u dougdaulton`.

```bash
cd deploy
export IMAGE_TAG=<merge commit SHA>
prod() { ../scripts/with-secrets.sh docker compose -f compose.yml -f compose.prod.yml -f compose.traefik.yml "$@"; }
prod pull
```

### 7. Switch production over

Downtime starts here and lasts a few minutes. Follow
[the cutover order in Import_Legacy.md](../docs/Import_Legacy.md#on-the-live-server-the-cutover-order):
stop the old app and take a final dump, start an empty `bugout_pgdata`, restore
the dump beside it as `bugout_legacy`, run `prod run --rm migrate` (Sane's
tables in the `sane` schema, then Bugout's in the `bugout` schema), dry run the
import, apply it, check the counts, then:

```bash
prod up -d
prod ps                                      # db, backend, frontend, backup up; backend healthy
```

`python -m app.cli db upgrade` refuses a database that still holds the old
app's tables in `public`, so the migrate step never runs on the old data in
place. Leave the old containers stopped, not removed, until you're happy (see
Rollback).

### 8. Switch the demo over

The demo uses the same images, its own project (`bugout-demo`) and a fresh
database. Its `migrate` service runs the migrations and Sane's demo seed
(fictional data), and its `worker` service (Sane's job worker, the same image)
wipes and re-seeds that data every 6 hours (Sane's `DEMO_RESET_CRON`).
`compose.demo.yml` sets `DEMO=1` and `DEMO_ALLOW_PRODUCTION_RESET=true` for
the demo only; production has no worker. It needs its own sane-core keys, not
production's, so it doesn't go through the secrets wrapper.

```bash
demo() { docker compose -f compose.yml -f compose.demo.yml -f compose.demo-traefik.yml "$@"; }
export BACKEND_IMAGE=ghcr.io/dougdaulton/bugout-backend:$IMAGE_TAG
export FRONTEND_IMAGE=ghcr.io/dougdaulton/bugout-frontend:$IMAGE_TAG
demokey() { op item get bugout-demo --vault "<vault ID>" --fields "label=$1" --reveal; }
export SECRET_KEY="$(demokey SECRET_KEY)"
export CONNECTIONS_MASTER_KEY="$(demokey CONNECTIONS_MASTER_KEY)"
demo pull
demo up -d --remove-orphans                  # replaces bugout-demo-web-1 and its old db container
unset SECRET_KEY CONNECTIONS_MASTER_KEY
```

The `bugout-demo` item holds two fields, `SECRET_KEY` and
`CONNECTIONS_MASTER_KEY`; generate each once as `.env.example` says, so every
deploy reuses them. The demo's database needs no password of its own: nothing
outside the server reaches it, and its data is fictional. The old
demo volume (`bugout-demo_pgdata-demo`) is no longer used; delete it when you
like.

### 9. Check it

```bash
curl -fsS https://bugout.report/api/v1/health        # {"status":"ok","version":...}
curl -fsS https://demo.bugout.report/api/v1/health
```

Then in a browser:

- **The demo loads:** <https://demo.bugout.report> shows the sign-in page,
  with "reset every 6 hours" under the button. **Enter as Admin** shows the
  live map under a "Demo site: live data" strip; **Simulate a fire** in that
  strip shows the made-up "Demo Ridge Fire" and the home banner at Level 2.
- **The demo resets itself:** `demo logs worker` shows `jobs.worker_starting`
  with `sane:demo_reset` among its tasks, and after the next 6-hour mark (UTC)
  a `demo.reset_done` line. To check at once:
  `demo exec worker python -m app.cli demo reset`.
- **Sign-in works:** at <https://bugout.report>, sign in with Google as the
  owner. Your places are there, carried over. Everyone signs in once again,
  because the session cookie changed.
- **Backups run:** `ls deploy/backups` shows a `bugout-*.sql.gz` within a minute.

When all of that is fine, remove the old containers:
`docker rm <old-web> <old-backup> <old-db>`. Keep the old volume and the step 2
dump for a while.

### Rollback (cutover)

```bash
prod down                                    # no -v: keeps bugout_pgdata
docker start <old-db> <old-web> <old-backup>
```

The old volume was never touched, so the old app comes back as it was. Changes
made on the new app after the cutover aren't in it.

## Each deploy

From `deploy/`, after the change merges and CI has published images
for its SHA:

```bash
export IMAGE_TAG=<merge commit SHA>
prod() { ../scripts/with-secrets.sh docker compose -f compose.yml -f compose.prod.yml -f compose.traefik.yml "$@"; }
prod pull && prod up -d
curl -fsS https://bugout.report/api/v1/health
```

Then the demo, as in step 8 (`demo pull && demo up -d`), and the checks in
step 9.

**Rollback:** run the same commands with the previous SHA. Migrations only go
forward, so if the bad release added one, restore from `deploy/backups/`
instead.

The demo's local, no-secrets mode is in [`docs/DEMO.md`](../docs/DEMO.md).
