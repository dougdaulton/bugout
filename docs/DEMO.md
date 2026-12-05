# Bugout demo mode

A fully isolated copy of Bugout seeded with **fictional** data, so anyone can
tour the whole app without touching production or any real data. It's the same
code as production, run with `DEMO=1`.

## Run it on your machine

From `deploy/`:

```bash
docker compose -f compose.yml -f compose.demo.yml up --build
```

Open http://localhost:3000 and press **Enter as Admin**. No accounts, keys or
1Password needed. `DEMO_PORT=8080` serves it on another port.

It starts five containers: the database, `migrate` (migrations, then Sane's
demo seed), the API, `worker` (Sane's job worker, which resets the data) and
the screens.

## What demo mode changes

- **Sign-in:** Google and email sign-in are replaced by sane-core's one-click
  demo sign-in, which only exists when `DEMO=1` (`POST /api/v1/auth/demo`).
  `DEMO_GOOGLE_SIGN_IN=1` adds Google back for the operator's own account (see
  below). It
  signs in as `demo@example.com`, the demo group's admin. (The old member login
  is gone; Sane's demo has one sign-in user.)
- **Data:** the deploy step runs Sane's demo seed (`python -m app.cli demo
  seed`, in the `migrate` service; it does nothing when the data is there).
  Sane makes the demo group and its first three users; Bugout's seeder
  (`backend/app/adapters/sql/demo_seed.py`, Bugout's `JOBS_MODULES` entry)
  names them and adds three more fictional members (Sane users, marked as demo
  data), landmarks across all 12 Zones of Concern, shared landmarks and two
  pending invites. All accounts are fictional `@example.com`. The API itself
  never seeds or resets.
- **Resets:** Sane's job worker (`python -m app.cli jobs worker`, the `worker`
  service) wipes the demo data and seeds it again on `DEMO_RESET_CRON` (Sane's
  default, every 6 hours, UTC): visitors' pins, members and invites go, the
  story comes back. The sign-in page and the map say how often ("Fictional
  data, reset every 6 hours"), from Sane's `GET /api/v1/auth/providers`.
  Visitors signed in during a reset are signed out.
- **What a reset deletes:** only demo data, as Sane decides it: the users and
  group Sane's seed marked (`demo_marks`), groups only demo users belong to,
  and what hangs off them. Bugout's seeder removes the demo group's landmarks
  first (Bugout's tables are outside Sane's metadata). An operator's own
  account, or any other group, is never touched. A kept account's membership
  and places in the demo group come back after the reset (below); anyone
  else's go with the group.
- **Production guard (Sane's):** the demo runs with `ENV=production`, and the
  reset deletes rows, so it also needs `DEMO_ALLOW_PRODUCTION_RESET=true`.
  `compose.demo.yml` sets it for the demo's containers; nothing else may.
- **Hazards:** the live fire and evacuation layers are replaced by a made-up
  "Demo Ridge Fire" with Level 1, 2 and 3 zones east of Spokane, so the colors,
  banners and route check have something to show. The map labels it DEMO.
  Set `DEMO_SCENARIO=0` to show the live layers instead. Weather alerts stay live.

## Keeping your own account through resets

For screenshots that stay put, the operator can sign in to the demo with their
own Google account and flag it "keep on demo reset". A reset then gives it back
its places and its role in the new demo group. No address goes in the
repository or the compose files.

1. On the demo server, set `DEMO_GOOGLE_SIGN_IN=1` beside the Google client
   (`AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET`), and add the demo's callback,
   `https://demo.bugout.report/api/auth/callback/google`, to that client in
   Google Cloud. The sign-in page then offers Google as well as the demo
   button. Sign-up there is by invite only, so nobody else can make an
   account.
2. Enter as Admin and invite your address on the admin screen.
3. Sign in with Google at that address (before the next reset, which clears
   invites).
4. On the server, make that account a Sane admin (it has to exist first):
   `docker compose -f compose.yml -f compose.demo.yml exec api python -m app.cli admin grant you@example.com`
   (`--force` if it is signed in).
5. On the admin screen, press **Keep on demo reset** beside your account.

Only a Sane admin can set or clear the flag: every visitor is the demo group's
admin, so the group role isn't enough. Others see "kept on demo reset" beside
the account. The flag is a membership in a holding group
(`bugout-demo-kept`), which is not demo data; a reset moves the kept account's
places there and back (`backend/app/adapters/sql/demo_seed.py`). The demo's
own accounts can't be kept.

## demo.bugout.report

The hosted demo runs on Rivendell from the same GHCR images as production, with
its own sane-core keys (`SECRET_KEY`, `CONNECTIONS_MASTER_KEY`), not
production's. The exact steps are
in [`deploy/README.md`](deploy/README.md), step 8. While Rivendell runs Traefik
the demo uses `compose.demo-traefik.yml`; once it moves to the shared Caddy,
`compose.demo-edge.yml` takes its place.

## Isolation

- Its own compose project (`bugout-demo`), so its own containers, network and
  database volume. It never points at the production database.
- The demo login, seeder, reset job and made-up fire only exist with `DEMO=1`.
- Production (`compose.prod.yml`) has no worker: the `worker` service in
  `compose.yml` sits behind a compose profile that only the demo file turns on.

## Reset now

```bash
docker compose -f compose.yml -f compose.demo.yml exec worker python -m app.cli demo reset
```

Or start from nothing: `docker compose -f compose.yml -f compose.demo.yml down
-v`, then up again; `migrate` seeds the new database.

`DEMO_RESET_CRON` changes the schedule (cron, UTC; a bad expression stops the
worker). In `scripts/dev.sh`'s demo mode there is no worker: `dev.sh` seeds
once, and `uv run python -m app.cli demo reset` in `backend/` resets by hand.
Sane's own write-up is its `docs/DEMO.md`.
