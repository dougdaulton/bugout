"""The made-up fire's shape: the wind, the ground, and the rings that follow its edge."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import shape

from app.domain.firesim import CELL_M, FireSimulator, LocalFrame, _grid, burn, fire_layers
from app.domain.geo import annotate_evac, status_for_point

pytestmark = pytest.mark.anyio

PLACE = (-117.4882, 47.7397)


def _flat() -> np.ndarray:
    xs, ys = _grid()
    return np.zeros((len(ys), len(xs)))


def test_on_flat_ground_the_fire_runs_with_the_wind():
    area, (sx, sy) = burn(_flat())
    west, south, east, north = area.bounds
    # The wind blows towards the east-northeast: the head runs much further
    # than the back.
    assert east - sx > 2 * (sx - west)
    assert north - sy > sy - south


def test_the_fire_runs_further_uphill():
    xs, ys = _grid()
    flat, _ = burn(_flat())
    # Ground that rises to the south (1 in 10) pulls the fire that way.
    rising_south = np.tile((-ys * 0.1)[:, None], (1, len(xs)))
    uphill, _ = burn(rising_south)
    assert uphill.bounds[1] < flat.bounds[1] - CELL_M


def test_the_rings_nest_and_follow_the_fire():
    layers = fire_layers(PLACE, None)
    zones = layers["evacZones"]["features"]
    assert [z["properties"]["EvacLevel"] for z in zones] == ["03", "02", "01"]
    rings = [shape(z["geometry"]) for z in zones]
    fire = shape(layers["firePerimeters"]["features"][0]["geometry"])
    # Level 3 holds the whole fire; the rings don't overlap.
    assert rings[0].buffer(1e-9).contains(fire)
    assert rings[0].intersection(rings[1]).area < 1e-9
    assert rings[1].intersection(rings[2]).area < 1e-9
    evac = annotate_evac(layers["evacZones"])
    assert status_for_point(*PLACE, evac).status == "l2"


def test_the_frame_round_trips_a_point():
    frame = LocalFrame(PLACE)
    lng, lat = frame.to_lnglat(np.array(1000.0), np.array(-500.0))
    assert frame.lnglat(1000.0, -500.0) == pytest.approx((float(lng), float(lat)), abs=1e-6)


class _Hill:
    def __init__(self) -> None:
        self.calls = 0

    async def heights(self, lng, lat):
        self.calls += 1
        # Rising to the south of the place, by latitude.
        return (PLACE[1] - np.asarray(lat)) * 11_000.0


class _Broken:
    async def heights(self, lng, lat):
        raise RuntimeError("tiles down")


async def test_terrain_shapes_the_fire_and_is_built_once_per_place():
    hill = _Hill()
    sim = FireSimulator(hill)
    shaped, terrain = await sim.layers(PLACE)
    again, _ = await sim.layers((PLACE[0] + 0.0001, PLACE[1]))  # same place, about 10 m off
    assert terrain is True and hill.calls == 1
    flat, _ = await FireSimulator().layers(PLACE)
    assert shaped["firePerimeters"] != flat["firePerimeters"]
    # Each caller gets its own copy: annotating one leaves the cache alone.
    annotate_evac(again["evacZones"])
    fresh, _ = await sim.layers(PLACE)
    assert "__level" not in fresh["evacZones"]["features"][0]["properties"]


async def test_without_terrain_the_fire_still_burns_on_flat_ground():
    layers, terrain = await FireSimulator(_Broken()).layers(PLACE)
    flat, _ = await FireSimulator().layers(PLACE)
    assert terrain is False and layers == flat


async def test_the_cache_keeps_only_the_newest_places():
    sim = FireSimulator(cache_size=2)
    for lng in (-117.0, -117.1, -117.2):
        await sim.layers((lng, 47.7))
    assert list(sim._cache) == [(-117.1, 47.7), (-117.2, 47.7)]
