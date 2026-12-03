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

## What demo mode changes

- **Sign-in:** Google and email sign-in are replaced by sane-core's one-click
  demo sign-in, which only exists when `DEMO=1` (`POST /api/v1/auth/demo`). It
  signs in as `demo@example.com`, the demo group's admin. (The old member login
  is gone; Sane's demo has one sign-in user.)
- **Data:** on start the API runs Sane's `seed_demo()` (idempotent), which runs
  Bugout's seeder: one admin and five fictional members (Sane users in Sane's
  demo group) with landmarks across all 12 Zones of Concern, shared landmarks
  and pending invites. All accounts are fictional `@example.com`.
  `python -m app.cli demo reset` wipes and re-seeds it.
- **Hazards:** the live fire and evacuation layers are replaced by a made-up
  "Demo Ridge Fire" with Level 1, 2 and 3 zones east of Spokane, so the colors,
  banners and route check have something to show. The map labels it DEMO.
  Set `DEMO_SCENARIO=0` to show the live layers instead. Weather alerts stay live.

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
- The demo login, seeder and made-up fire only exist with `DEMO=1`.

To reset: `docker compose -f compose.yml -f compose.demo.yml down -v`, then up
again. The next start re-seeds.
