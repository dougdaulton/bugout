# Prior Art

Bugout is a thin layer over other people's work: the Sane platform, public
fire and evacuation data, and OpenStreetMap services. This page credits them
and says plainly which parts, if any, are new.

Licences and full notice texts are in [`THIRD_PARTY_NOTICES`](../THIRD_PARTY_NOTICES)
(written by `scripts/licenses.py`). This page is the readable credit list, not
the legal one.

Last reviewed: December 2026, at 26.00.093.

## Built on Sane

Bugout runs on [Sane](https://github.com/tortu-community/sane) (Apache-2.0), which
gives it sign-in, sessions, users, groups, invites, encrypted service keys,
rate limits, demo mode, the job worker and the error format. Two Sane plugins
do real work here: **maps** fetches and caches the fire and zone layers and
runs the route check's geometry, and **costs** serves the running costs in
[`Costs.md`](Costs.md). Sane's own credits are in
[its prior-art page](https://github.com/tortu-community/sane/blob/main/docs/PRIOR_ART.md).

## Code copied in

| What | From | Licence | Where |
|---|---|---|---|
| Spec, plan and tasks templates and scripts | [GitHub Spec Kit](https://github.com/github/spec-kit) | MIT | `.specify/`, notice in `.specify/LICENSE.spec-kit` |
| CI workflows (security, licences, tenant isolation, release) and Semgrep XSS rules | Sane | Apache-2.0 | `.github/workflows/sane-*.yml`, `.semgrep/xss.yml` |
| Old Trails Fire perimeters (August 2026), simplified to about 50 m | NIFC WFIGS daily perimeters | US public data | `backend/app/domain/data/` |

No other third-party code is copied in. The zone and route logic in
`backend/app/domain/geo.py` was ported from Bugout's own earlier TypeScript,
which used [Turf.js](https://turfjs.org) (MIT); Turf's rules are kept, its code
isn't.

## Open data and services

| Source | Used for | Terms |
|---|---|---|
| [NIFC WFIGS](https://data-nifc.opendata.arcgis.com) current perimeters and incident points | The fire layer | US interagency public data |
| [Spokane Regional Emergency Communications](https://srec911.maps.arcgis.com) evacuation areas | Zones and levels | Public service; Bugout is a planning aid, not the official source |
| [National Weather Service](https://www.weather.gov/documentation/services-web-api) alerts | Alerts at a point | US public domain |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) tiles | Base map | Data © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/); credited on the map with a link to the copyright page |
| [Nominatim](https://nominatim.org) | Address search | [Usage policy](https://operations.osmfoundation.org/policies/nominatim/): calls are spaced a second apart and answers cached |
| [openrouteservice](https://openrouteservice.org) by HeiGIT | Driving routes for "is the way out safe?" | Free plan, OSM data; credited in the map footer |
| [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) (USGS 3DEP, SRTM, GMTED2010 and others) | Ground heights for the demo's simulated fire | Credited on the map while used; full list in [`DEMO.md`](DEMO.md) |
| [Ready.gov](https://www.ready.gov), [American Red Cross](https://www.redcross.org), [CDC](https://www.cdc.gov) | Starting kit checklists and hazard pages | Listed as sources under the lists |
| Spokane County's evacuation-levels guideline | Level 1/2/3 wording | Linked in the app |

Production still uses OpenStreetMap's public tile servers. Their
[tile policy](https://operations.osmfoundation.org/policies/tiles/) rules out
heavy use, which a fire near Spokane would bring; moving to a paid or own tile
server (`MAPS_TILE_URL`) is an open deploy decision.

## Libraries

| Project | Licence | What Bugout uses it for |
|---|---|---|
| [FastAPI](https://fastapi.tiangolo.com), [Uvicorn](https://www.uvicorn.org) | MIT, BSD-3-Clause | The API |
| [SQLAlchemy 2](https://www.sqlalchemy.org), [Alembic](https://alembic.sqlalchemy.org), [asyncpg](https://github.com/MagicStack/asyncpg) | MIT, MIT, Apache-2.0 | Postgres access and migrations |
| [Shapely](https://shapely.readthedocs.io) (on GEOS, LGPL-2.1) | BSD-3-Clause | All zone and route geometry |
| [NumPy](https://numpy.org) | BSD-3-Clause | The simulated fire's grid |
| [Pillow](https://python-pillow.org) | MIT-CMU | Reading elevation tiles |
| [httpx](https://www.python-httpx.org) | BSD-3-Clause | Calls to the feeds |
| [Next.js](https://nextjs.org), [React](https://react.dev) | MIT | The screens |
| [Leaflet](https://leafletjs.com) | BSD-2-Clause | The map |
| [next-intl](https://next-intl.dev) | MIT | English, Spanish and French |
| [Tailwind CSS](https://tailwindcss.com) | MIT | Styling |

Plus Sane's own dependencies, including psycopg (LGPL-3.0, used unmodified).

## Standards and ideas borrowed

| Idea | From | In Bugout |
|---|---|---|
| Ready, Set, Go evacuation levels | Washington State and Spokane County | Level 1/2/3 colours and wording |
| Ports and adapters | Alistair Cockburn's hexagonal architecture, through Sane | `backend/app/domain/` behind `ports.py` |
| Elliptical wind-driven spread, shortest arrival time on a grid | Huygens-ellipse spread (as in FARSITE) and Finney's Minimum Travel Time (as in FlamMap) | `backend/app/domain/firesim.py`, done crudely: no fuels, moisture or weather, and not Rothermel |
| Spec, then plan, then tasks | GitHub Spec Kit | Every feature |

## Built and checked with

uv, hatchling, pytest, ruff, pip-audit, pnpm, TypeScript, ESLint, Vitest,
Playwright with axe-core, Docker, gitleaks, Semgrep, Trivy and GitHub Actions.

## What's new here

None of Bugout's features is new on its own. One is a combination we didn't
find elsewhere; the rest are common, and the big apps do more.

| Feature | Closest prior art | Verdict |
|---|---|---|
| A practice fire placed upwind of your own home, on real terrain, driving your own zone statuses and route check so you can rehearse | [BlazeMap](https://github.com/hzhao65/blaze-map), FlamMap's MTT, Concord Consortium's [wildfire model](https://github.com/concord-consortium/wildfire-model); none tied to your own plan | Fresh combination (the fire model itself is cruder than these) |
| Your places graded by the evacuation zone and level they sit in | [Genasys Protect](https://genasys.com/genasys-protect-app/) saved addresses, Watch Duty Places, the FEMA app; all of these also notify you, Bugout doesn't | Already common |
| "Is the way out safe?": your route checked against fire perimeters and Level 2/3 zones | Google Maps crisis alerts on routes, Spokane's Ladris tool, Perimeter | Already common |
| Replay of the Old Trails Fire from mapped perimeters | NWCG progression maps, open-source fire explorers | Already common; the level rings are Bugout's drawing, not the official orders |
| "Unknown", never "all clear", when a feed is down, checked by 41 labelled cases in CI | Standard fail-safe practice | Already common, and the part most worth trusting |

## Keeping this page current

When a pull request adds a dependency, a data source or service, copied code,
or a feature we think is new, it updates this page in the same pull request,
and `python3 scripts/licenses.py notices` rewrites `THIRD_PARTY_NOTICES`.
