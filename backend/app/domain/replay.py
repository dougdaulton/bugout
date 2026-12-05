"""The demo's Replay view: the real Old Trails Fire of August 2026, step by step.

The fire started west of Spokane on August 1, 2026 (incident 2026-WANES-001845).
Its mapped perimeters come from NIFC's WFIGS Daily Perimeters service, copied
into ``data/old_trails_2026.geojson`` and simplified to about 50 m, because
NIFC keeps incident files only for a while. They are public, uncopyrighted US
interagency data; the screens credit NIFC whenever the replay is on.

What is real and what Bugout draws:

- **Real:** where and when the fire was reported, and each mapped perimeter
  with its time and acreage, from NIFC's records. The perimeter times read as
  Pacific wall-clock time (the night ones fall at IR-flight hours); the report
  and containment times are NIFC's own UTC times, shown here in Pacific time.
- **Drawn by Bugout:** the evacuation levels. The official orders weren't
  published as data, so Levels 3, 2 and 1 are rings around each mapped
  perimeter (1.5, 3.6 and 6 km, as in the Simulate view), and every ring's
  name says so.

The screens step through ``REPLAY_FRAMES`` on a sped-up clock (``?view=replay
&step=N``); each step's layers are built once and copied per request.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any, Literal

import shapely
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from .firesim import RING_M, LocalFrame
from .geo import annotate_evac
from .models import FeatureCollection, LngLat

FIRE_NAME = "Old Trails Fire"
INCIDENT_ID = "2026-WANES-001845"
# Where NIFC's record puts the fire's start.
ORIGIN: LngLat = (-117.533414, 47.683851)

DEMO_REPLAY_NOTICE = "Demo: replay of the August 2026 fire using historical data, not a live alert"
# Its string in app/locales, for the screens' other languages.
DEMO_REPLAY_NOTICE_KEY = "bugout.demo.replay_notice"

FrameKind = Literal["reported", "mapped", "contained"]


@dataclass(frozen=True)
class ReplayFrame:
    """One step of the replay.

    ``at`` is the time the step shows, with its offset. ``perimeter`` indexes the
    data file's features (None before the first map). ``zones`` says whether
    Bugout draws the level rings around it.
    """

    at: str
    kind: FrameKind
    perimeter: int | None
    zones: bool
    acres: int | None = None


REPLAY_FRAMES: tuple[ReplayFrame, ...] = (
    ReplayFrame("2026-08-01T11:59:00-07:00", "reported", None, zones=False),
    ReplayFrame("2026-08-01T15:34:00-07:00", "mapped", 0, zones=True, acres=2335),
    ReplayFrame("2026-08-01T19:12:00-07:00", "mapped", 1, zones=True, acres=3510),
    ReplayFrame("2026-08-03T03:57:00-07:00", "mapped", 2, zones=True, acres=3621),
    # Contained on Aug 18; the last mapped perimeter stays, the rings go.
    ReplayFrame("2026-08-18T18:00:00-07:00", "contained", 2, zones=False, acres=3621),
)
LAST_STEP = len(REPLAY_FRAMES) - 1


_FRAME = LocalFrame(ORIGIN)


@cache
def perimeters() -> tuple[dict[str, Any], ...]:
    """The mapped perimeters' GeoJSON geometries, in the order the data file lists them."""
    text = resources.files(__package__).joinpath("data/old_trails_2026.geojson").read_text()
    return tuple(f["geometry"] for f in json.loads(text)["features"])


def _metres(geom: BaseGeometry) -> BaseGeometry:
    """[lng, lat] to metres east and north of the fire's start."""
    origin = (_FRAME.lng, _FRAME.lat)
    scale = (_FRAME.m_per_deg_lng, _FRAME.m_per_deg_lat)
    return shapely.transform(geom, lambda xy: (xy - origin) * scale)


def _rings(perimeter: dict[str, Any]) -> list[dict[str, Any]]:
    """Levels 3, 2 and 1 as rings around ``perimeter``, worked out in metres."""
    metric = _metres(shape(perimeter))
    zones = []
    inner: BaseGeometry | None = None
    for level in (3, 2, 1):
        outer = metric.buffer(RING_M[level], quad_segs=8).simplify(30)
        ring = outer if inner is None else outer.difference(inner)
        zones.append(
            {
                "type": "Feature",
                "geometry": _FRAME.geometry(ring),
                # Same field names and coded levels as the official SREC layer.
                "properties": {
                    "IncidentName": (
                        f"{FIRE_NAME}: Level {level} ring drawn by Bugout, not the official zone"
                    ),
                    "EvacLevel": f"0{level}",
                },
            }
        )
        inner = outer
    return zones


@cache
def frame_layers(step: int) -> dict[str, FeatureCollection]:
    """The three layers (evac rings, perimeter, start) at ``step``. Shared: copy before use."""
    f = REPLAY_FRAMES[step]
    label = f"{FIRE_NAME} (August 2026)"
    zones: list[dict[str, Any]] = []
    perims: list[dict[str, Any]] = []
    if f.perimeter is not None:
        geom = perimeters()[f.perimeter]
        perims.append(
            {
                "type": "Feature",
                "geometry": geom,
                "properties": {"poly_IncidentName": label, "acres": f.acres},
            }
        )
        if f.zones:
            zones = _rings(geom)
    return {
        "evacZones": {"type": "FeatureCollection", "features": zones},
        "firePerimeters": {"type": "FeatureCollection", "features": perims},
        "fireLocations": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": list(ORIGIN)},
                    "properties": {"IncidentName": label},
                }
            ],
        },
    }


def timeline() -> list[dict[str, Any]]:
    """Every step's time, kind and acres, for the screens' clock."""
    return [{"at": f.at, "kind": f.kind, "acres": f.acres} for f in REPLAY_FRAMES]


class ReplayHazards:
    """``HazardFeed`` on one step of the Old Trails replay."""

    notice = DEMO_REPLAY_NOTICE
    notice_key = DEMO_REPLAY_NOTICE_KEY
    simulation = None

    def __init__(self, step: int = 0) -> None:
        if not 0 <= step <= LAST_STEP:
            raise ValueError(f"replay step {step} is outside 0..{LAST_STEP}")
        layers = copy.deepcopy(frame_layers(step))
        self._evac = annotate_evac(layers["evacZones"])
        self._perimeters = layers["firePerimeters"]
        self._locations = layers["fireLocations"]
        # For the screens: which step this is, the whole timeline, and the source.
        self.replay: dict[str, Any] = {
            "step": step,
            "steps": timeline(),
            "incident": INCIDENT_ID,
        }

    async def evac_zones(self) -> FeatureCollection:
        return self._evac

    async def fire_perimeters(self) -> FeatureCollection:
        return self._perimeters

    async def fire_locations(self) -> FeatureCollection:
        return self._locations
