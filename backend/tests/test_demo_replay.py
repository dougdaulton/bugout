"""The demo's Replay view: the real Old Trails Fire, step by step, labelled as a replay."""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources

import pytest
from sane_core.demo import seed_demo
from shapely.geometry import Point, shape

from app.domain import replay
from app.domain.demo import SIM_PLACE
from app.domain.geo import status_for_point
from app.domain.hazards import MapDataService
from app.domain.replay import DEMO_REPLAY_NOTICE, LAST_STEP, REPLAY_FRAMES, ReplayHazards

from .conftest import load_demo_seeders
from .test_api import build, client, demo_login

pytestmark = pytest.mark.anyio

# The demo admin's seeded home (the Spokane zone's centre, offset as in demo.py).
ADMIN_HOME = (-117.43 - 0.02, 47.66 + 0.012)


def test_the_data_file_names_its_source_and_holds_valid_perimeters():
    text = resources.files("app.domain").joinpath("data/old_trails_2026.geojson").read_text()
    data = json.loads(text)
    assert "NIFC" in data["source"] and "2026-WANES-001845" in data["source"]
    shapes = [shape(f["geometry"]) for f in data["features"]]
    assert all(s.is_valid and not s.is_empty for s in shapes)
    # Each perimeter is mapped no earlier than the one before it.
    times = [f["properties"]["polygonTime"] for f in data["features"]]
    assert times == sorted(times)


def test_the_steps_run_forward_and_point_at_real_perimeters():
    times = [datetime.fromisoformat(f.at) for f in REPLAY_FRAMES]
    assert times == sorted(times) and all(t.tzinfo for t in times)
    assert REPLAY_FRAMES[0].kind == "reported" and REPLAY_FRAMES[-1].kind == "contained"
    count = len(replay.perimeters())
    for f in REPLAY_FRAMES:
        assert f.perimeter is None or 0 <= f.perimeter < count
        # Rings are only drawn around a mapped perimeter.
        assert not f.zones or f.perimeter is not None


async def test_rings_grow_with_the_fire_and_go_when_it_is_contained():
    def status(step: int, point: tuple[float, float]) -> str:
        return status_for_point(*point, ReplayHazards(step)._evac).status

    # Reported: the start is on the map, nothing is mapped yet, no rings.
    first = ReplayHazards(0)
    assert (await first.evac_zones())["features"] == []
    assert (await first.fire_perimeters())["features"] == []
    assert len((await first.fire_locations())["features"]) == 1

    # Mapped: the fire's start sits in Level 3; the ring order holds outward.
    for step, f in enumerate(REPLAY_FRAMES):
        if f.zones:
            assert status(step, replay.ORIGIN) == "l3"
    # By the Aug 3 map the fire reached the Safeway's side of town.
    assert status(3, SIM_PLACE) == "l3"
    assert status(3, ADMIN_HOME) == "l1"
    assert status(0, ADMIN_HOME) == "none"

    # Contained: the last perimeter stays, the rings go.
    last = ReplayHazards(LAST_STEP)
    assert (await last.evac_zones())["features"] == []
    assert (await last.fire_perimeters())["features"]


async def test_the_replay_is_labelled_as_history_and_its_rings_as_bugouts():
    snap = await MapDataService(ReplayHazards(1)).snapshot()
    assert snap.notice == DEMO_REPLAY_NOTICE and "not a live alert" in snap.notice
    names = [f["properties"]["__name"] for f in snap.evac_zones["features"]]
    assert len(names) == 3 and all("drawn by Bugout" in n for n in names)
    assert snap.replay is not None and snap.replay["step"] == 1
    assert len(snap.replay["steps"]) == len(REPLAY_FRAMES)
    assert snap.simulation is None


def test_a_step_outside_the_timeline_is_refused():
    with pytest.raises(ValueError):
        ReplayHazards(LAST_STEP + 1)


def test_each_request_gets_its_own_copy():
    a, b = ReplayHazards(2), ReplayHazards(2)
    assert a._evac is not b._evac
    ring = shape(a._evac["features"][0]["geometry"])
    assert ring.contains(Point(replay.ORIGIN))


@pytest.fixture
async def replay_app(configure, database_url):
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    app = build(database_url, demo=True)
    async for s in app.state.container.db.session():
        await seed_demo(s)
    yield app
    await app.state.container.close()


async def test_the_replay_steps_through_the_api(replay_app):
    async with client(replay_app) as c:
        md = (await c.get(f"/api/v1/map-data?view=replay&step={LAST_STEP}")).json()
        assert md["notice"] == DEMO_REPLAY_NOTICE and md["simulation"] is None
        assert md["replay"]["step"] == LAST_STEP
        assert [s["kind"] for s in md["replay"]["steps"]][-1] == "contained"
        assert (await c.get("/api/v1/map-data?view=replay&step=99")).status_code == 422
        assert (await c.get("/api/v1/map-data")).json()["replay"] is None

        await demo_login(c)
        before = (await c.get("/api/v1/landmarks/status?view=replay&step=0")).json()
        assert before["home"]["status"] == "none"
        during = (await c.get("/api/v1/landmarks/status?view=replay&step=3")).json()
        assert during["home"]["status"] == "l1"


async def test_production_ignores_the_replay_view(configure, database_url):
    await configure(DEMO="false")
    app = build(database_url)
    try:
        async with client(app) as c:
            body = (await c.get("/api/v1/map-data?view=replay&step=2")).json()
            assert body["notice"] is None and body["replay"] is None
    finally:
        await app.state.container.close()
