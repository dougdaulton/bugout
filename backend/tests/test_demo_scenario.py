"""The demo's made-up fire: it must tell a clear story and say it isn't real."""

from __future__ import annotations

import pytest
from sane_plugin_maps import InlineSource, get_layer

from app.adapters.sane.maps import (
    EVAC_ZONES,
    LAYER_IDS,
    MapsHazardFeed,
    bugout_layers,
    register_layers,
)
from app.api.container import Container
from app.config import Settings
from app.domain.catalog import ZONES
from app.domain.demo import DEMO_SCENARIO_NOTICE, DEMO_USERS
from app.domain.geo import status_for_point
from app.domain.hazards import MapDataService

pytestmark = pytest.mark.anyio


@pytest.fixture
def scenario_feed() -> MapsHazardFeed:
    """The made-up fire, served through the maps plugin as the demo serves it."""
    register_layers(bugout_layers(scenario=True))
    return MapsHazardFeed(notice=DEMO_SCENARIO_NOTICE)


def _admin_place(name: str) -> tuple[float, float]:
    admin = next(u for u in DEMO_USERS if u.key == "demo-admin")
    place = next(p for p in admin.places if p.name == name)
    zone = next(z for z in ZONES if z.id == place.zone_id)
    return zone.lng + place.d_lng, zone.lat + place.d_lat


async def test_scenario_puts_the_demo_home_in_level_2_and_the_rally_point_outside(scenario_feed):
    evac = await scenario_feed.evac_zones()
    home = status_for_point(*_admin_place("Home"), evac)
    rally = status_for_point(*_admin_place("Family rally point"), evac)
    assert home.status == "l2" and "fictional" in (home.zone_name or "")
    assert rally.status == "none"


async def test_scenario_is_labelled_as_not_real(scenario_feed):
    snap = await MapDataService(scenario_feed).snapshot()
    assert snap.notice and "Not real" in snap.notice
    names = [f["properties"]["__name"] for f in snap.evac_zones["features"]]
    assert names and all("fictional" in n for n in names)
    assert snap.fire_perimeters["features"] and snap.fire_locations["features"]


async def test_demo_uses_the_scenario_and_production_never_does():
    url = "postgresql+asyncpg://bugout:bugout@localhost:5432/never-connected"

    def sources() -> set[bool]:
        return {isinstance(get_layer(i).source, InlineSource) for i in LAYER_IDS}

    for settings, made_up in (
        (Settings(_env_file=None, database_url=url, demo=True), True),
        (Settings(_env_file=None, database_url=url, demo=False), False),
        (Settings(_env_file=None, database_url=url, demo=True, demo_scenario=False), False),
    ):
        container = Container.build(settings)
        try:
            # Layers are registered app-wide, so check each build before the next.
            assert sources() == {made_up}
            assert bool(container.hazards.notice) is made_up  # type: ignore[attr-defined]
        finally:
            await container.close()
    assert get_layer(EVAC_ZONES) is not None
