"""The demo's Simulate view: a made-up fire that tells a clear story and says it isn't real."""

from __future__ import annotations

import math

import pytest
from sane_core.demo import seed_demo
from sane_plugin_maps import InlineSource, get_layer

from app.adapters.sane.maps import LAYER_IDS
from app.api.container import Container
from app.config import Settings
from app.domain.catalog import ZONES
from app.domain.demo import DEMO_SCENARIO_NOTICE, DEMO_USERS, SIM_PLACE, SIM_PLACE_NAME
from app.domain.firesim import FireSimulator
from app.domain.geo import status_for_point
from app.domain.hazards import MapDataService
from app.domain.models import Landmark
from app.domain.simulation import SimulatedHazards, home_anchor

from .conftest import load_demo_seeders
from .test_api import build, client, demo_login

pytestmark = pytest.mark.anyio

FLAT = FireSimulator()


async def _fire(home=None) -> SimulatedHazards:
    return await SimulatedHazards.around(FLAT, home)


def _admin_place(name: str) -> tuple[float, float]:
    admin = next(u for u in DEMO_USERS if u.key == "demo-admin")
    place = next(p for p in admin.places if p.name == name)
    zone = next(z for z in ZONES if z.id == place.zone_id)
    return zone.lng + place.d_lng, zone.lat + place.d_lat


async def test_the_fire_puts_the_home_in_level_2_and_the_rally_point_outside():
    home = _admin_place("Home")
    evac = await (await _fire(home)).evac_zones()
    at_home = status_for_point(*home, evac)
    rally = status_for_point(*_admin_place("Family rally point"), evac)
    assert at_home.status == "l2" and "fictional" in (at_home.zone_name or "")
    assert rally.status == "none"


@pytest.mark.parametrize("home", [(-117.4882, 47.7397), (-80.19, 25.77), (151.2, -33.87)])
async def test_the_fire_follows_the_home_anywhere(home):
    feed = await _fire(home)
    evac = await feed.evac_zones()
    assert status_for_point(*home, evac).status == "l2"
    # Level 3 lies west, between the home and the fire.
    west = (home[0] - 0.03, home[1])
    assert status_for_point(*west, evac).status == "l3"
    # Level 1 lies downwind, to the east, and then nothing.
    east = (home[0] + 0.03 / max(math.cos(math.radians(home[1])), 0.17), home[1])
    assert status_for_point(*east, evac).status == "l1"
    assert feed.simulation == {"anchor": list(home), "place": None, "terrain": False}


async def test_without_a_home_the_fire_is_placed_around_the_fixed_place():
    feed = await _fire(None)
    assert status_for_point(*SIM_PLACE, await feed.evac_zones()).status == "l2"
    assert feed.simulation == {"anchor": list(SIM_PLACE), "place": SIM_PLACE_NAME, "terrain": False}


async def test_the_simulation_is_labelled_as_not_real():
    snap = await MapDataService(await _fire()).snapshot()
    assert snap.notice and "not a live alert" in snap.notice
    names = [f["properties"]["__name"] for f in snap.evac_zones["features"]]
    assert names and all("fictional" in n for n in names)
    assert snap.fire_perimeters["features"] and snap.fire_locations["features"]
    assert snap.simulation and snap.simulation["place"] == SIM_PLACE_NAME


def test_only_the_users_own_first_home_places_the_fire():
    def lm(id: str, user: str, kind: str, lng: float, created: int) -> Landmark:
        from datetime import UTC, datetime

        return Landmark(
            id=id,
            user_id=user,
            name=id,
            kind=kind,  # type: ignore[arg-type]
            lat=47.0,
            lng=lng,
            notes=None,
            shared=True,
            created_at=datetime(2026, 12, created, tzinfo=UTC),
        )

    marks = [
        lm("theirs", "u2", "home", -1.0, 1),
        lm("rally", "u1", "rally", -2.0, 1),
        lm("second", "u1", "home", -3.0, 3),
        lm("first", "u1", "home", -4.0, 2),
    ]
    assert home_anchor(marks, "u1") == (-4.0, 47.0)
    assert home_anchor(marks, "u3") is None


async def test_every_site_registers_the_live_layers_and_only_a_demo_simulates():
    url = "postgresql+asyncpg://bugout:bugout@localhost:5432/never-connected"
    for settings, simulates in (
        (Settings(_env_file=None, database_url=url, demo=True), True),
        (Settings(_env_file=None, database_url=url, demo=False), False),
        (Settings(_env_file=None, database_url=url, demo=True, demo_scenario=False), False),
    ):
        container = Container.build(settings)
        try:
            assert not any(isinstance(get_layer(i).source, InlineSource) for i in LAYER_IDS)
            assert container.simulates is simulates
        finally:
            await container.close()


@pytest.fixture
async def sim_app(configure, database_url):
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    app = build(database_url, demo=True)
    async for s in app.state.container.db.session():
        await seed_demo(s)
    yield app
    await app.state.container.close()


async def test_simulate_places_the_fire_around_the_callers_home(sim_app):
    async with client(sim_app) as c:
        assert (await c.get("/api/v1/map-layers")).json()["simulate"] is True

        live = (await c.get("/api/v1/map-data")).json()
        assert live["notice"] is None and live["simulation"] is None

        signed_out = (await c.get("/api/v1/map-data?view=simulated")).json()
        assert signed_out["notice"] == DEMO_SCENARIO_NOTICE
        assert signed_out["simulation"] == {
            "anchor": list(SIM_PLACE),
            "place": SIM_PLACE_NAME,
            "terrain": False,
        }

        await demo_login(c)
        home = _admin_place("Home")
        mine = (await c.get("/api/v1/map-data?view=simulated")).json()
        assert mine["simulation"]["place"] is None
        assert mine["simulation"]["anchor"] == pytest.approx(list(home), abs=1e-6)

        status = (await c.get("/api/v1/landmarks/status?view=simulated")).json()
        assert status["home"]["status"] == "l2"
        live_status = (await c.get("/api/v1/landmarks/status")).json()
        assert live_status["home"]["status"] != "l2"

        marks = {m["name"]: m["id"] for m in (await c.get("/api/v1/landmarks")).json()}
        body = {"fromId": marks["Home"], "toId": marks["Family rally point"]}
        sim_route = (await c.post("/api/v1/route-danger?view=simulated", json=body)).json()
        assert sim_route["worst"] == "l2"


async def test_production_ignores_the_simulated_view(configure, database_url):
    await configure(DEMO="false")
    app = build(database_url)
    try:
        async with client(app) as c:
            assert (await c.get("/api/v1/map-layers")).json()["simulate"] is False
            body = (await c.get("/api/v1/map-data?view=simulated")).json()
            assert body["notice"] is None and body["simulation"] is None
    finally:
        await app.state.container.close()
