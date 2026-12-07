<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
  <img src="docs/images/logo-light.svg" alt="Bugout" width="300">
</picture>

**A wildfire and evacuation-zone map that helps Spokane-area households plan their way out.**

[![License: Apache-2.0](https://img.shields.io/github/license/dougdaulton/bugout)](LICENSE)
[![CI](https://github.com/dougdaulton/bugout/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/dougdaulton/bugout/actions/workflows/ci.yml)

[Live demo](https://demo.bugout.report) · [Docs](docs/) · [Features](docs/FEATURES.md) · [Screenshots](docs/SCREENSHOTS.md) · [Changelog](CHANGELOG.md)

<img src="docs/images/map-simulated-fire.png" alt="Bugout's map with a simulated fire: the home pin sits in the Level 2 ring and the banner says Be Set" width="900">

</div>

> **Planning aid only, not an official alert tool.** For life-safety, rely on
> **Alert Spokane / CodeRed** and **Watch Duty**. Spokane's own evacuation map
> carries the same warning.

## What it does

- **Browse without an account.** Active fire, official evacuation zones and NWS alerts for anyone who opens the map.
- **Your places, graded.** Drop home, rally points and people; each shows the evacuation level it sits in.
- **Is the way out safe?** Checks the route between two places for fire perimeters and Level 2 or 3 zones.
- **Never a false all-clear.** If a data feed is down, places read "status unknown", not "no order".
- **Ready before the order.** Go-bag and shelter-in-place checklists for 12 zones of concern, in English, Spanish and French.

[See all features](docs/FEATURES.md)

## Quickstart

Try it in the browser: open the [live demo](https://demo.bugout.report) and press **Enter as Admin** (fictional data, reset every 6 hours).

Or run the same demo on your machine with Docker, no accounts or keys:

```bash
git clone https://github.com/dougdaulton/bugout.git && cd bugout
```

```bash
docker compose -f deploy/compose.yml -f deploy/compose.demo.yml up --build
```

Then open <http://localhost:3000> and press **Enter as Admin**.

<details>
<summary>Develop locally (Python, Node and Postgres in Docker)</summary>

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 24 with corepack (pnpm), and Docker for the dev database.

```bash
scripts/dev.sh     # Postgres in Docker, API on :8000, screens on :3000
```

```bash
scripts/test.sh    # what CI runs; add --postgres and --e2e for more
```

Without a `.env`, `dev.sh` starts in demo mode. Secrets, settings and deploys are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

</details>

## How it's built

Runs on [Sane](https://github.com/tortu-ai/sane): Python 3.12 + FastAPI + SQLAlchemy + Postgres for all the logic, a thin Next.js 15 + Leaflet app for the screens. Sign-in, users, sessions and the map feeds come from Sane ([docs/SANE.md](docs/SANE.md)).

```
backend/            Python API: zone grading, landmarks, route check, alerts, admin
frontend/           Next.js screens and their tests
deploy/             compose files and Dockerfiles (prod, demo, dev)
scripts/            dev, test and secrets helpers
docs/               features, screenshots, development, testing, Sane notes
charter/            the project's constitution and its variables
.specify/           GitHub Spec Kit specs, plans and tasks
.github/            CI, publish and Sane's shared security gates
```

## Status

**Alpha.** Live at [bugout.report](https://bugout.report), on sane-core 1.1.0a3, no release tagged yet.

- **Works today:** everything above, open sign-up, and the demo's simulated fire and replay of the August 2026 Old Trails Fire.
- **Next:** evacuation zones for a second county, and the screens onto Sane's UI package ([roadmap](docs/zones-of-concern-roadmap.md)).
- **How it's checked:** CI on every pull request, plus a scored geospatial eval ([docs/TESTING.md](docs/TESTING.md)).

## Credits

Built on open-source software and open data; see [PRIOR_ART.md](docs/PRIOR_ART.md) for what it draws on and what is new. Co-coded with AI agents ([how](docs/Built_With_AI.md)).

---

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache-2.0](LICENSE)

Built by [Doug Daulton](https://github.com/dougdaulton) / [Tortu](https://tortu.ai)
