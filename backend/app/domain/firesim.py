"""The demo's made-up fire, shaped by terrain and wind, with zones that follow its edge.

How it works, in short:

1. A grid about 19 x 16 km (200 m cells) is laid around the place the fire is
   placed around (the visitor's home, or the fixed public place). Its heights
   come from an ``ElevationSource``; without one, the ground is flat.
2. The fire starts 4.5 km upwind of that place. The wind blows from the
   west-southwest (250 degrees), Spokane's usual summer wind.
3. Spread time across each step of the grid follows two rules of thumb from fire
   behaviour: a fire runs fastest with the wind (an ellipse about seven times
   faster at the head than at the back), and faster uphill than down
   (``exp(3 * rise / run)``, kept between 0.4x and 3x). The shortest arrival
   time to every cell is found with Dijkstra's algorithm.
4. The fire burns until it is 2.4 km from the place, whichever way it got there,
   so the place sits in Level 2.
5. Level 3 covers the fire and 1.5 km around it, Level 2 out to 3.6 km, and
   Level 1 out to 6 km: rings that follow the fire's edge.

It is a picture for a demo, not a fire model anyone should plan by.
"""

from __future__ import annotations

import asyncio
import copy
import heapq
import math
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

import numpy as np
from shapely import box, unary_union
from shapely.geometry import Polygon, mapping
from shapely.geometry.base import BaseGeometry

from .models import LngLat
from .ports import ElevationSource

FIRE_NAME = "Demo Ridge Fire"

CELL_M = 200.0
# The grid, in metres east and north of the place (the fire is to the west).
WEST_M, EAST_M = -11_000.0, 8_000.0
SOUTH_M, NORTH_M = -8_000.0, 8_000.0

WIND_FROM_DEG = 250.0
IGNITION_UPWIND_M = 4_500.0
# How eccentric the wind-driven ellipse is: head/back speed = (1+e)/(1-e).
ECCENTRICITY = 0.75
SLOPE_GAIN = 3.0
SLOPE_RANGE = (0.4, 3.0)

STOP_FROM_PLACE_M = 2_400.0
RING_M = {3: 1_500.0, 2: 3_600.0, 1: 6_000.0}
ZONE_LETTER = {3: "C", 2: "B", 1: "A"}

_KM_PER_DEG_LAT = 111.13
_KM_PER_DEG_LNG_EQUATOR = 111.32

# 16 neighbours: the 8 around a cell plus the knight's moves, so the fire's
# edge isn't drawn as an octagon.
_STEPS = [
    (dx, dy)
    for dx in range(-2, 3)
    for dy in range(-2, 3)
    if (dx, dy) != (0, 0) and math.gcd(abs(dx), abs(dy)) == 1
]


class LocalFrame:
    """Metres east and north of a place, to and from [lng, lat]."""

    def __init__(self, place: LngLat) -> None:
        self.lng, self.lat = place
        # Near the poles a degree of longitude shrinks to nothing; cap the stretch.
        self.m_per_deg_lng = (
            _KM_PER_DEG_LNG_EQUATOR * 1000 * max(math.cos(math.radians(self.lat)), 0.17)
        )
        self.m_per_deg_lat = _KM_PER_DEG_LAT * 1000

    def to_lnglat(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return self.lng + x / self.m_per_deg_lng, self.lat + y / self.m_per_deg_lat

    def lnglat(self, x: float, y: float) -> tuple[float, float]:
        """One point, rounded to 6 decimals (about 10 cm)."""
        return (
            round(self.lng + float(x) / self.m_per_deg_lng, 6),
            round(self.lat + float(y) / self.m_per_deg_lat, 6),
        )

    def geometry(self, geom: BaseGeometry) -> dict[str, Any]:
        """A metric shapely geometry as GeoJSON in [lng, lat], to 6 decimals."""

        def convert(coords: Any) -> list[list[float]]:
            return [list(self.lnglat(x, y)) for x, y, *_ in coords]

        def polygon(p: Polygon) -> list[list[list[float]]]:
            return [convert(p.exterior.coords), *(convert(i.coords) for i in p.interiors)]

        if geom.geom_type == "Polygon":
            return {"type": "Polygon", "coordinates": polygon(geom)}  # type: ignore[arg-type]
        if geom.geom_type == "MultiPolygon":
            return {
                "type": "MultiPolygon",
                "coordinates": [polygon(p) for p in geom.geoms],  # type: ignore[attr-defined]
            }
        return mapping(geom)  # pragma: no cover - only polygons are drawn


def _grid() -> tuple[np.ndarray, np.ndarray]:
    xs = np.arange(WEST_M, EAST_M + CELL_M / 2, CELL_M)
    ys = np.arange(SOUTH_M, NORTH_M + CELL_M / 2, CELL_M)
    return xs, ys


def _wind_toward() -> tuple[float, float]:
    toward = math.radians(WIND_FROM_DEG + 180.0)
    return math.sin(toward), math.cos(toward)


def arrival_times(heights: np.ndarray, start: tuple[int, int]) -> np.ndarray:
    """Hours (at a unit base speed of 1 m/h) for the fire to reach each cell from ``start``.

    ``heights`` is (rows = south to north, cols = west to east) in metres.
    """
    rows, cols = heights.shape
    wx, wy = _wind_toward()
    e = ECCENTRICITY
    lo, hi = SLOPE_RANGE
    # Each step's flat-ground speed by its direction against the wind.
    step_base = []
    for dx, dy in _STEPS:
        run = CELL_M * math.hypot(dx, dy)
        cos_d = (dx * wx + dy * wy) / math.hypot(dx, dy)
        speed = (1 - e) / (1 - e * cos_d)
        step_base.append((dx, dy, run, speed))
    times = np.full((rows, cols), np.inf)
    sr, sc = start
    times[sr, sc] = 0.0
    queue: list[tuple[float, int, int]] = [(0.0, sr, sc)]
    h = heights
    while queue:
        t, r, c = heapq.heappop(queue)
        if t > times[r, c]:
            continue
        here = h[r, c]
        for dx, dy, run, speed in step_base:
            rr, cc = r + dy, c + dx
            if not (0 <= rr < rows and 0 <= cc < cols):
                continue
            slope = math.exp(SLOPE_GAIN * (h[rr, cc] - here) / run)
            nt = t + run / (speed * min(max(slope, lo), hi))
            if nt < times[rr, cc]:
                times[rr, cc] = nt
                heapq.heappush(queue, (nt, rr, cc))
    return times


def _cells(mask: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> BaseGeometry:
    half = CELL_M / 2
    rows, cols = np.nonzero(mask)
    squares = [
        box(xs[c] - half, ys[r] - half, xs[c] + half, ys[r] + half)
        for r, c in zip(rows, cols, strict=True)
    ]
    # Round off the cells' corners, so the edge reads as a fire's, not a staircase.
    return unary_union(squares).buffer(half, quad_segs=4).buffer(-half, quad_segs=4).simplify(40)


def burn(heights: np.ndarray) -> tuple[BaseGeometry, tuple[float, float]]:
    """The fire's area (metres around the place) and its start, on ``heights``."""
    xs, ys = _grid()
    wx, wy = _wind_toward()
    ix, iy = -wx * IGNITION_UPWIND_M, -wy * IGNITION_UPWIND_M
    start = (int(round((iy - SOUTH_M) / CELL_M)), int(round((ix - WEST_M) / CELL_M)))
    times = arrival_times(heights, start)
    gx, gy = np.meshgrid(xs, ys)
    near_place = np.hypot(gx, gy) <= STOP_FROM_PLACE_M
    stop = float(times[near_place].min())
    area = _cells(times < stop, xs, ys)
    return area, (float(xs[start[1]]), float(ys[start[0]]))


def fire_layers(place: LngLat, heights: np.ndarray | None) -> dict[str, dict]:
    """The three layers (evac zones, perimeter, start), in [lng, lat] around ``place``."""
    xs, ys = _grid()
    if heights is None:
        heights = np.zeros((len(ys), len(xs)))
    area, (sx, sy) = burn(heights)
    frame = LocalFrame(place)
    label = f"{FIRE_NAME} (fictional)"
    zones = []
    inner: BaseGeometry | None = None
    for level in (3, 2, 1):
        outer = area.buffer(RING_M[level], quad_segs=8).simplify(30)
        ring = outer if inner is None else outer.difference(inner)
        zones.append(
            {
                "type": "Feature",
                "geometry": frame.geometry(ring),
                # Same field names and coded levels as the official SREC layer.
                "properties": {
                    "IncidentName": f"{FIRE_NAME}, Zone {ZONE_LETTER[level]} (fictional)",
                    "EvacLevel": f"0{level}",
                },
            }
        )
        inner = outer
    return {
        "evacZones": {"type": "FeatureCollection", "features": zones},
        "firePerimeters": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": frame.geometry(area),
                    "properties": {"poly_IncidentName": label},
                }
            ],
        },
        "fireLocations": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": list(frame.lnglat(sx, sy))},
                    "properties": {"IncidentName": label},
                }
            ],
        },
    }


class FireSimulator:
    """Builds the fire around a place, once per place (rounded to about 100 m).

    With no ``terrain``, or when it can't be read, the ground is flat: the fire
    still follows the wind.
    """

    def __init__(
        self,
        terrain: ElevationSource | None = None,
        *,
        cache_size: int = 64,
        build: Callable[[LngLat, np.ndarray | None], dict[str, dict]] = fire_layers,
    ) -> None:
        self.terrain = terrain
        self.cache_size = cache_size
        self._build = build
        self._cache: OrderedDict[tuple[float, float], tuple[dict[str, dict], bool]] = OrderedDict()
        self._locks: dict[tuple[float, float], asyncio.Lock] = {}

    async def _heights(self, place: LngLat) -> np.ndarray | None:
        if self.terrain is None:
            return None
        xs, ys = _grid()
        gx, gy = np.meshgrid(xs, ys)
        lng, lat = LocalFrame(place).to_lnglat(gx, gy)
        try:
            return await self.terrain.heights(lng, lat)
        except Exception:  # noqa: BLE001 - no terrain means flat ground, not no fire
            return None

    async def layers(self, place: LngLat) -> tuple[dict[str, dict], bool]:
        """Fresh copies of the layers around ``place``, and whether terrain shaped them."""
        key = (round(place[0], 3), round(place[1], 3))
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            if key not in self._cache:
                heights = await self._heights(key)
                built = await asyncio.to_thread(self._build, key, heights)
                self._cache[key] = (built, heights is not None)
                while len(self._cache) > self.cache_size:
                    old, _ = self._cache.popitem(last=False)
                    self._locks.pop(old, None)
            self._cache.move_to_end(key)
            built, shaped = self._cache[key]
        # The feed annotates evac properties in place, so hand out copies.
        return copy.deepcopy(built), shaped
