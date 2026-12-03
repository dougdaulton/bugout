"""A made-up fire for the demo instance, served through the same port as the live feed."""

from __future__ import annotations

from ...domain.demo import DEMO_SCENARIO_NOTICE, DEMO_SCENARIO_NOTICE_KEY, demo_scenario_layers
from ...domain.geo import annotate_evac
from ...domain.models import FeatureCollection


class ScenarioHazardFeed:
    """Implements ``HazardFeed`` with fictional layers. Used only when DEMO=1."""

    notice = DEMO_SCENARIO_NOTICE
    notice_key = DEMO_SCENARIO_NOTICE_KEY

    async def evac_zones(self) -> FeatureCollection:
        return annotate_evac(demo_scenario_layers()["evacZones"])

    async def fire_perimeters(self) -> FeatureCollection:
        return demo_scenario_layers()["firePerimeters"]

    async def fire_locations(self) -> FeatureCollection:
        return demo_scenario_layers()["fireLocations"]
