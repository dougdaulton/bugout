# Importing a Bugout database from before Sane

Bugout before Sane kept its own tables in Postgres's `public` schema. Bugout on
Sane keeps people, memberships and invites in Sane's `sane` schema and the
landmarks in the `bugout` schema. A database of the old kind isn't upgraded in
place. Instead you upgrade a new, empty database and run a one-time import that
reads a copy of the old one:

```bash
python -m app.cli import-legacy --from-url <old database>           # dry run
python -m app.cli import-legacy --from-url <old database> --apply   # import
```

`DATABASE_URL` is the new database, as for every other command. The code is
`backend/app/adapters/sql/legacy_import.py`; [`SANE.md`](SANE.md) has the
background.

## What it carries, and what it doesn't

| Old (`public`) | New |
|---|---|
| `users` | `sane.users` (email in lower case, `name` as `display_name`, `email_verified` as `email_verified_at`, `created_at` kept) and an approved membership in the `bugout` group with the old role, `admin` or `member` |
| `invites` that nobody claimed | `sane.invites` for the `bugout` group: role `member`, a fresh token, open for 365 days (`INVITE_TTL_DAYS`) |
| `landmarks` | `bugout.landmarks` in the `bugout` group and persona `default`, owned by the new user ids, with new ids and the old `created_at` and `updated_at` |
| `auth_sessions`, `magic_link_tokens`, and Auth.js's `sessions`, `accounts`, `verification_tokens` | not carried: everyone signs in again, and Google is linked again by the proved email |

Bugout's own invites never expired, so every unclaimed invite counts as open.
An invite is skipped when it was claimed, when its email is already a member,
when it repeats an earlier invite for the same email, or when the new database
already has an open invite for that email.

If an email already has a Sane user (someone signed in on the new app first),
that user is reused, and only the blanks in it (display name, verified time)
are filled. If that user is already an approved member of the group, the
membership is kept as it is, and the report says so when its role differs from
the old one.

## How it behaves

- **Dry run by default.** Without `--apply` it reports what it would do,
  counts and problems, in a read-only transaction. `--dry-run` says so
  explicitly.
- **Problems stop it.** A user without an email who owns landmarks, two users
  whose emails differ only in case, an email whose Sane account was deleted, or
  a landmark of an unknown kind is a problem. With any problem, `--apply`
  writes nothing and exits with status 1. Fix the copy of the old database and
  run again.
- **One transaction.** `--apply` writes everything in one transaction, which
  rolls back on any error. Two imports at once can't both run: the second waits
  for the first, then finds it done.
- **Runs once.** The import ends with a Sane audit event, action
  `bugout.legacy_import`, holding the counts. A later run finds it, says
  "Already imported" and does nothing. Audit events can't be changed or
  deleted, so the record stays.
- **Only reads the old database.** It reads in a read-only transaction and
  never drops or changes the old tables. After a successful import it prints
  the SQL that removes them, for you to run later by hand.
- **Not on a demo.** It refuses to run with `DEMO=1`.

The old database has to be a separate database because Sane's own migration
track creates `users`, `sessions`, `invites` and `magic_link_tokens` in
`public` before moving them into `sane`, and the old tables have those names.
So `python -m app.cli db upgrade` refuses a database that still holds them,
with a pointer here.

## Rehearse on a copy first

Use a `pg_dump` of the old database (the cutover's step 2 makes one) and the
local dev Postgres from `deploy/compose.dev.yml`. From the repo's root:

```bash
docker compose -f deploy/compose.dev.yml up -d --wait
dev_psql() { docker compose -f deploy/compose.dev.yml exec -T db psql -v ON_ERROR_STOP=1 -U bugout "$@"; }
dev_psql -d postgres -c 'CREATE DATABASE bugout_legacy'
dev_psql -d postgres -c 'CREATE DATABASE bugout_import_test'
dev_psql -d postgres -c 'CREATE ROLE firetracker'   # the dump's owner role, if it names one you lack
gunzip -c ~/bugout-pre-cutover-<date>.sql.gz | dev_psql -d bugout_legacy
```

Then upgrade the empty database and import into it:

```bash
cd backend
export DATABASE_URL=postgresql://bugout:bugout@127.0.0.1:5432/bugout_import_test
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
export CONNECTIONS_MASTER_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
uv run python -m app.cli db upgrade
uv run python -m app.cli import-legacy --from-url postgresql://bugout:bugout@127.0.0.1:5432/bugout_legacy
uv run python -m app.cli import-legacy --from-url postgresql://bugout:bugout@127.0.0.1:5432/bugout_legacy --apply
```

Check the counts as below, then drop both scratch databases.

## On the live server: the cutover order

This replaces the volume copy in step 7 of the cutover in
[`deploy/README.md`](../deploy/README.md). Steps 1 to 6 there stay as they
are. Keep `POSTGRES_USER` and `POSTGRES_DB` in `deploy/.env` set to the old
values (`firetracker`), so the role the dump names exists in the new database
server. Work in `deploy/`, with the `prod` function from step 6.

The order is: start an empty database, restore the old one beside it, upgrade
the empty one, dry run, import, check, then start the app.

```bash
# 1. Stop the old app, take the final dump, stop the old database.
docker stop ft-web-1 ft-backup-1
dump=~/bugout-final-$(date +%F).sql.gz
docker exec ft-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$dump"
ls -l "$dump"                                # more than a few hundred bytes
docker stop ft-db-1

# 2. A new, empty volume and database. The old volume is left untouched.
docker volume create bugout_pgdata
prod up -d --wait db

# 3. The old database, restored beside the new one as bugout_legacy.
prod exec -T db sh -c 'createdb -U "$POSTGRES_USER" bugout_legacy'
gunzip -c "$dump" \
  | prod exec -T db sh -c 'psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d bugout_legacy'

# 4. Upgrade the empty database: Sane's track, then Bugout's.
prod run --rm migrate

# 5. Dry run, then import. The old database's URL is DATABASE_URL with
#    bugout_legacy as its database, so the password stays out of your shell.
legacy() { prod run --rm migrate sh -c 'python -m app.cli import-legacy --from-url "${DATABASE_URL%/*}/bugout_legacy" "$@"' sh "$@"; }
legacy                                       # the dry run
```

Read the dry run before you apply. If it lists problems, fix them in
`bugout_legacy` with `psql` (never in the old volume) and run it again. Then:

```bash
legacy --apply
```

Check the counts (next section), then start the app:

```bash
prod up -d
prod ps                                      # backend healthy
curl -fsS https://bugout.report/api/v1/health
```

Then carry on with step 8 of the cutover. Rollback is the cutover's own: the
old volume was never touched, so `prod down` and starting the `ft-*`
containers brings the old app back.

## Check the counts

In the old copy:

```bash
prod exec -T db sh -c 'psql -U "$POSTGRES_USER" -d bugout_legacy' <<'SQL'
SELECT (SELECT count(*) FROM public.users) AS users,
       (SELECT count(*) FROM public.invites WHERE accepted_at IS NULL) AS unclaimed_invites,
       (SELECT count(*) FROM public.landmarks) AS landmarks;
SQL
```

In the new database:

```bash
prod exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT (SELECT count(*) FROM sane.memberships m JOIN sane.tenants t ON t.id = m.tenant_id
         WHERE t.slug = 'bugout' AND m.status = 'approved') AS members,
       (SELECT count(*) FROM sane.invites i JOIN sane.tenants t ON t.id = i.tenant_id
         WHERE t.slug = 'bugout' AND i.accepted_at IS NULL AND i.revoked_at IS NULL) AS open_invites,
       (SELECT count(*) FROM bugout.landmarks) AS landmarks;
SELECT occurred_at, details FROM sane.audit_events WHERE action = 'bugout.legacy_import';
SQL
```

Members should equal the old users, and landmarks the old landmarks. Open
invites can be fewer than the unclaimed ones: the import report gives the
reason for each one it skipped. The audit event's `details` hold the same
numbers the `--apply` report printed.

## Cleanup, later and by hand

Nothing removes the old tables for you. Once the new app has run for a while
and you're happy, either drop the restored copy, which holds nothing else:

```bash
prod exec -T db sh -c 'dropdb -U "$POSTGRES_USER" bugout_legacy'
```

or, connected to the old database, run the SQL the import printed. For a
database the Next.js app made it is:

```sql
DROP TABLE public.landmarks, public.invites, public.sessions, public.accounts, public.verification_tokens, public.users;
DROP TYPE public.landmark_kind, public.role;
```

and for one the Python backend had migrated (with `auth_sessions`,
`magic_link_tokens` and its `alembic_version`):

```sql
DROP TABLE public.landmarks, public.invites, public.auth_sessions, public.magic_link_tokens, public.sessions, public.accounts, public.verification_tokens, public.users, public.alembic_version;
```

The import prints exactly the tables and types it found, so prefer its output.
Keep the old volume and the dumps until you no longer want a way back.
