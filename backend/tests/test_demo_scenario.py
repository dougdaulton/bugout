"""The demo's made-up fire: it must tell a clear story and say it isn't real."""

from __future__ import annotations

import pytest

from app.adapters.standalone.scenario import ScenarioHazardFeed
from app.api.container import Container
from app.config import Settings
from app.domain.catalog import ZONES
from app.domain.demo import DEMO_USERS
from app.domain.geo import status_for_point
from app.domain.hazards import MapDataService

pytestmark = pytest.mark.anyio


def _admin_place(name: str) -> tuple[float, float]:
    admin = next(u for u in DEMO_USERS if u.key == "demo-admin")
    place = next(p for p in admin.places if p.name == name)
    zone = next(z for z in ZONES if z.id == place.zone_id)
    return zone.lng + place.d_lng, zone.lat + place.d_lat


async def test_scenario_puts_the_demo_home_in_level_2_and_the_rally_point_outside():
    evac = await ScenarioHazardFeed().evac_zones()
    home = status_for_point(*_admin_place("Home"), evac)
    rally = status_for_point(*_admin_place("Family rally point"), evac)
    assert home.status == "l2" and "fictional" in (home.zone_name or "")
    assert rally.status == "none"


async def test_scenario_is_labelled_as_not_real():
    snap = await MapDataService(ScenarioHazardFeed()).snapshot()
    assert snap.notice and "Not real" in snap.notice
    names = [f["properties"]["__name"] for f in snap.evac_zones["features"]]
    assert names and all("fictional" in n for n in names)
    assert snap.fire_perimeters["features"] and snap.fire_locations["features"]


async def test_demo_uses_the_scenario_and_production_never_does():
    url = "postgresql+asyncpg://bugout:bugout@localhost:5432/never-connected"
    demo = Container.build(Settings(_env_file=None, database_url=url, demo=True))
    live = Container.build(Settings(_env_file=None, database_url=url, demo=False))
    opted_out = Container.build(
        Settings(_env_file=None, database_url=url, demo=True, demo_scenario=False)
    )
    try:
        assert isinstance(demo.hazards, ScenarioHazardFeed)
        assert not isinstance(live.hazards, ScenarioHazardFeed)
        assert not isinstance(opted_out.hazards, ScenarioHazardFeed)
    finally:
        for c in (demo, live, opted_out):
            await c.close()
