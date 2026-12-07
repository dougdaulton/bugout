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
  demo sign-in, which only exists when `DEMO=1` (`POST /api/v1/auth/demo`). It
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
  account, or any other group, is never touched.
- **Production guard (Sane's):** the demo runs with `ENV=production`, and the
  reset deletes rows, so it also needs `DEMO_ALLOW_PRODUCTION_RESET=true`.
  `compose.demo.yml` sets it for the demo's containers; nothing else may.
- **Hazards:** the map opens on the live fire and evacuation layers. A thin
  strip above the alert banner says so, and its **Simulate a fire** button
  swaps in a made-up "Demo Ridge Fire" with Level 1, 2 and 3 zones, so the
  colors, banners and route check have something to show. The fire is placed
  around the visitor's own first home, or, signed out or with no home, around a
  fixed public place (the Safeway on Indian Trail Road in north Spokane). The
  strip then reads "Demo: simulated fire, not a live alert", and the place
  statuses and route check use the same fire (`?view=simulated` on
  `/map-data`, `/landmarks/status` and `/route-danger`). Production ignores
  that view. Set `DEMO_SCENARIO=0` to hide the button. Weather alerts stay live.
- **How the made-up fire is shaped** (`backend/app/domain/firesim.py`): it
  starts 4.5 km west-southwest of the place and spreads with a
  west-southwest wind (Spokane's usual summer wind), fastest downwind and
  faster uphill, over a 200 m grid of real ground heights. It burns until it
  is 2.4 km from the place. The zones are rings that follow its edge: Level 3
  out to 1.5 km from the fire, Level 2 to 3.6 km (the place sits here), Level
  1 to 6 km. Each place's fire is built once (under a second) and kept in
  memory. It is a picture for a demo, not a fire model to plan by.
- **Replay Aug 2026** (`backend/app/domain/replay.py`): the strip's second
  button replays the real Old Trails Fire (August 1, 2026, west of Spokane;
  NIFC incident 2026-WANES-001845) on a sped-up clock, 5 seconds a step:
  reported at 11:59 AM, mapped at 3:34 PM and 7:12 PM, mapped again on Aug 3
  at 3:57 AM, contained Aug 18. The perimeters are NIFC's (WFIGS Daily
  Perimeters), copied into `backend/app/domain/data/old_trails_2026.geojson`
  and simplified to about 50 m; the map credits NIFC while the replay is on.
  The evacuation levels are Bugout's own rings around each perimeter (the
  same 1.5, 3.6 and 6 km as the made-up fire), not the official orders, and
  each ring's name says so. The strip reads "Demo: replay of the August 2026
  fire using historical data, not a live alert", with a Pacific-time clock
  and pause, restart and skip. Statuses and the route check follow the step
  on the map (`?view=replay&step=N`); production ignores that view.

## Terrain data

The made-up fire reads ground heights from the free
[AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (Terrarium
PNGs at zoom 12, about 25 m a pixel; no account or key), downloaded as needed
and cached in memory. The map credits them while the simulated fire is shown.
`DEMO_TERRAIN=0` skips the downloads, and the fire burns on flat ground; so it
does when the tiles can't be read. The tiles' sources, as their
[attribution](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
asks:

- ArcticDEM terrain data DEM(s) were created from DigitalGlobe, Inc., imagery
  and funded under National Science Foundation awards 1043681, 1559691, and
  1542736;
- Australia terrain data © Commonwealth of Australia (Geoscience Australia)
  2017;
- Austria terrain data © offene Daten Österreichs – Digitales Geländemodell
  (DGM) Österreich;
- Canada terrain data contains information licensed under the Open Government
  Licence – Canada;
- Europe terrain data produced using Copernicus data and information funded by
  the European Union - EU-DEM layers;
- Global ETOPO1 terrain data U.S. National Oceanic and Atmospheric
  Administration
- Mexico terrain data source: INEGI, Continental relief, 2016;
- New Zealand terrain data Copyright 2011 Crown copyright (c) Land Information
  New Zealand and the New Zealand Government (All rights reserved);
- Norway terrain data © Kartverket;
- United Kingdom terrain data © Environment Agency copyright and/or database
  right 2015. All rights reserved;
- United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data
  courtesy of the U.S. Geological Survey.

## demo.bugout.report

The hosted demo runs on the same server as production, from the same GHCR images, with
its own sane-core keys (`SECRET_KEY`, `CONNECTIONS_MASTER_KEY`), not
production's. The exact steps are
in [`deploy/README.md`](../deploy/README.md), step 8. While the server runs Traefik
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
