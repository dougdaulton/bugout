"""The demo's Simulate view: the made-up fire, placed around the visitor's home.

A demo site serves the live layers by default. A visitor who presses Simulate
asks for this view instead (``?view=simulated``); the map, their places'
statuses and the route check then all read the same made-up fire, placed
around their own home, or around a fixed public place when they have none.
The fire itself is ``firesim``'s: shaped by the wind and, where heights can be
read, by the ground.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .demo import DEMO_SCENARIO_NOTICE, DEMO_SCENARIO_NOTICE_KEY, SIM_PLACE, SIM_PLACE_NAME
from .firesim import FireSimulator
from .geo import annotate_evac
from .models import FeatureCollection, Landmark, LngLat


def home_anchor(landmarks: Iterable[Landmark], user_id: str) -> LngLat | None:
    """The user's own first home, as [lng, lat]; None when they have none.

    Only their own: a shared home of someone else's never places their fire.
    """
    homes = [lm for lm in landmarks if lm.kind == "home" and lm.user_id == user_id]
    if not homes:
        return None
    first = min(homes, key=lambda lm: (lm.created_at is None, lm.created_at or 0, lm.id))
    return (first.lng, first.lat)


class SimulatedHazards:
    """``HazardFeed`` on the made-up fire's layers, placed around ``home`` or the fixed place."""

    notice = DEMO_SCENARIO_NOTICE
    notice_key = DEMO_SCENARIO_NOTICE_KEY

    def __init__(
        self, layers: dict[str, dict], home: LngLat | None = None, *, terrain: bool = False
    ) -> None:
        self._evac = annotate_evac(layers["evacZones"])
        self._perimeters = layers["firePerimeters"]
        self._locations = layers["fireLocations"]
        anchor = home or SIM_PLACE
        # Where the fire was placed, for the screens: the fixed place is named
        # and drawn; a visitor's own home is already on their map. ``terrain``
        # says the ground shaped it, so the screens credit the elevation data.
        self.simulation: dict[str, Any] = {
            "anchor": list(anchor),
            "place": None if home else SIM_PLACE_NAME,
            "terrain": terrain,
        }

    @classmethod
    async def around(cls, simulator: FireSimulator, home: LngLat | None = None) -> SimulatedHazards:
        """The fire ``simulator`` builds around ``home``, or around the fixed place."""
        layers, terrain = await simulator.layers(home or SIM_PLACE)
        return cls(layers, home, terrain=terrain)

    async def evac_zones(self) -> FeatureCollection:
        return self._evac

    async def fire_perimeters(self) -> FeatureCollection:
        return self._perimeters

    async def fire_locations(self) -> FeatureCollection:
        return self._locations
