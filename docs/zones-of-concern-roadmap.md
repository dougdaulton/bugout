# Bugout — Zones of Concern & multi-hazard roadmap

Draft spec (2026-06-17). Expands Bugout (Spokane wildfire prototype) into
**Bugout**: personal, multi-hazard preparedness + situational awareness for the
places and people you care about. This is a proposal to react to, not final.

## The vision (Doug's words, distilled)
Track multiple **Zones of Concern** (places where family/friends live), each with
its *own* relevant disasters, and for each show: live official alerts, the
person's status, and a **bug-out kit** tuned to that hazard. Admin can
pre-provision accounts and set people's home bases before they ever log in.

Example zones & their hazard profiles:
| Zone | Primary hazards |
|---|---|
| San Juan, PR | Hurricane, flood, earthquake |
| Coastal Carolina | Hurricane, storm surge, flood, tornado |
| New York City | Winter storm / bomb cyclone, coastal flood, heat, hurricane |
| Cincinnati, OH | Tornado, winter storm, flood |
| Seattle, WA | Earthquake, tsunami, winter storm, wildfire smoke |
| Las Vegas, NV | Extreme heat, flash flood, earthquake |
| Spokane, WA (us) | Wildfire (+ official SREC evac zones) |
| Santa Fe, NM ⚠ | Wildfire, winter storm, flash flood, drought |
| Waukesha, WI | Tornado, winter storm / bomb cyclone, flood |
| Pueblo, CO | Wildfire, tornado, winter storm, flash flood, heat |
| Miami, FL | Hurricane, storm surge, flood, tornado, heat |
| Naples, FL | Hurricane, storm surge, flood, heat |

> ⚠ "Santa Fe" — assumed **Santa Fe, New Mexico**. If you meant Santa Fe in
> Mexico (e.g. Mexico City's Santa Fe district), the hazard profile shifts to
> earthquake + urban flooding, and it's outside NWS coverage (international —
> needs a different alert source). Confirm.

## Core concepts (new data model)
- **Zone of Concern** — a saved place (lat/lng + label + region) with a
  **hazard profile** (ordered list of relevant hazard types). Can be global
  (admin, shared) or personal.
- **Home Base** — a user's primary zone + their address within it. A user picks
  one Zone of Concern as home base and drops their address (reuses the existing
  geocode + landmark flow).
- **Hazard type** — `wildfire | hurricane | tornado | winter_storm | flood |
  earthquake | tsunami | heat`. Drives which data layers, which alert filters,
  which kit, and how the left panel/profile renders.
- **Bug-out kit** — a data-driven checklist per hazard: a **base/all-hazards**
  kit plus hazard-specific add-ons (hurricane, tornado, wildfire, winter, quake…).
- **Account provisioning** — admin creates a user (email) + assigns home base +
  address; on first login they land straight on their configured view. (Extends
  the shared/admin + `ALLOWED_EMAILS`/invite model already in place.)

## Data sources (the key unlock: mostly one feed)
- **NWS / NOAA `api.weather.gov/alerts/active`** — official active alerts as
  GeoJSON, by point or state, covering **hurricane, tornado, winter storm,
  flood, coastal/surge, heat, tsunami** warnings — including Puerto Rico. One
  authoritative, key-less feed (just needs a User-Agent) generalizes our
  "evac zones" overlay into "active official alerts" for *any* US location.
- **USGS earthquakes** — `earthquake.usgs.gov` GeoJSON (real-time) for
  Seattle / Vegas / PR seismic.
- **NHC (National Hurricane Center)** — forecast cone + track GIS for live
  hurricanes specifically (richer than the alert polygon).
- **NIFC WFIGS** — wildfire perimeters/points (already wired).
- **Local evac zones** — county-specific (SREC for Spokane; already wired).
  Other regions rely on NWS alerts + local where available.

## How it maps onto what we've built
- `landmarks` → generalize to **home base + per-zone places**; we keep the
  kind/zone-status/shared model.
- evac-zone overlay → **multi-hazard alert overlay** (NWS alerts), with the
  SREC evac layer as the Spokane-specific case.
- `LEVEL_GUIDE` (Ready/Set/Go) → **per-hazard profile** content.
- per-level checklists → **bug-out kits** (base + per-hazard), data-driven like
  `LEVEL_GUIDE`.
- HOME risk banner → **per-zone status banner** keyed to that zone's hazards.
- admin/shared landmarks + `ALLOWED_EMAILS` → **account provisioning**.

## Proposed phasing
- **P1 — Zones of Concern shell.** Left/bottom zone selector; saved zones (seed
  the 7 above as shared/admin); switching a zone re-centers the map and swaps the
  hazard profile. No new data yet — fire/evac still only real in Spokane.
- **P2 — Multi-hazard alerts via NWS.** Add an `alerts` layer from
  `api.weather.gov` filtered to the active zone's hazard profile; status banner
  reads "active <hazard> warning for <zone>." Add USGS quakes.
- **P3 — Bug-out kits.** Data-driven kit library (base + per hazard); show the
  kit(s) for the active zone; checkable, printable. (Optionally per-user saved
  state.)
- **P4 — Home base + provisioning.** User sets a zone as home base + address;
  admin pre-provisions accounts (email + assigned home base) so they log in to a
  ready view. NHC hurricane cones; richer per-zone profiles.

## Open questions
1. Is a Zone of Concern a *fixed* admin-curated set (you define them) or can any
   user add their own? (Proposal: admin-curated shared zones + users add personal.)
2. US-only to start (NWS coverage incl. PR), or do we need international later?
3. Bug-out kit source — base on Ready.gov / Red Cross lists, editable by admin?
4. Does "home base" replace the current single-map view, or is the Spokane fire
   map just one zone among many?
