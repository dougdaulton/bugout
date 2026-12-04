"""Service keys as Sane Connections: the router reads its key from one, and the startup seed.

Over a real (migrated) Postgres database; openrouteservice is a fake HTTP
transport. Test keys are made-up strings.
"""

from __future__ import annotations

import json

import httpx
import pytest
from sane_core.auth.service import create_user
from sane_core.connections.models import Connection, HealthStatus

from app.adapters.sql import connections as app_connections
from app.adapters.sql.connections import (
    OPENROUTESERVICE,
    AppApiKey,
    find_api_key_connection,
    seed_api_key,
    seed_from_env,
    set_api_key,
)
from app.adapters.sql.database import Database
from app.adapters.standalone.feeds import OpenRouteServiceRouter

ORS_DIRECTIONS = "https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson"

pytestmark = pytest.mark.anyio

KEY = "test-ors-key-one"
OTHER_KEY = "test-ors-key-two"
ORIGIN, DEST = (-117.40, 47.66), (-117.20, 47.70)


class FakeOrs:
    """openrouteservice's directions endpoint: accepts only ``accept``."""

    def __init__(self, accept: str, url: str = ORS_DIRECTIONS) -> None:
        self.accept = accept
        self.url = url
        self.seen: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == self.url
        self.seen.append(request.headers.get("Authorization"))
        if request.headers.get("Authorization") != self.accept:
            return httpx.Response(403, json={"error": "Access to this API has been disallowed"})
        coords = json.loads(request.content)["coordinates"]
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [coords[0], [-117.3, 47.68], coords[1]]},
                        "properties": {"summary": {"distance": 16093.44, "duration": 1200}},
                    }
                ]
            },
        )


class Log:
    """Stands in for the module's logger: the formatted lines it would write."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def _line(self, msg: str, *args: object) -> None:
        self.lines.append(msg % args)

    info = warning = _line

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@pytest.fixture
def log(monkeypatch) -> Log:
    recorder = Log()
    monkeypatch.setattr(app_connections, "log", recorder)
    return recorder


@pytest.fixture
async def db(database_url):
    database = Database(database_url)
    yield database
    await database.dispose()


async def _admin(db: Database):
    async with db.sessionmaker() as s:
        user = await create_user(s, email="admin@example.com", email_verified=True)
        await s.commit()
        return user


async def _row(db: Database) -> Connection | None:
    async with db.sessionmaker() as s:
        return await find_api_key_connection(s, OPENROUTESERVICE.name)


async def test_router_reads_its_key_from_the_connection(db):
    ors = FakeOrs(accept=KEY)
    async with httpx.AsyncClient(transport=httpx.MockTransport(ors)) as http:
        router = OpenRouteServiceRouter(http, AppApiKey(db, OPENROUTESERVICE))

        # No connection: no call, and the domain falls back to a straight line.
        assert await router.driving_route(ORIGIN, DEST) is None
        assert ors.seen == []

        admin = await _admin(db)
        async with db.sessionmaker() as s:
            await set_api_key(s, OPENROUTESERVICE.name, KEY, actor=admin)
            await s.commit()

        route = await router.driving_route(ORIGIN, DEST)
        assert route is not None and route.mode == "driving"
        assert round(route.distance_miles or 0, 3) == 10 and route.duration_min == 20
        assert ors.seen == [KEY]
        row = await _row(db)
        assert row is not None and row.health_status == HealthStatus.OK
        assert row.last_used_at is not None

        # Replaced at /admin: the next call uses the new key, no restart. The
        # service refuses it here, so the connection is marked failed.
        async with db.sessionmaker() as s:
            await set_api_key(s, OPENROUTESERVICE.name, OTHER_KEY, actor=admin)
            await s.commit()
        assert await router.driving_route(ORIGIN, DEST) is None
        assert ors.seen[-1] == OTHER_KEY
        row = await _row(db)
        assert row is not None and row.health_status == HealthStatus.FAILED

    # Stored encrypted, owned by the app.
    assert row.owner_kind == "app" and row.owner_id == "bugout"
    assert row.provider_type.value == "custom-api-key"
    assert KEY not in row.encrypted_credentials and OTHER_KEY not in row.encrypted_credentials


async def test_seed_from_env_creates_once_and_never_overwrites(db, log):
    assert await seed_api_key(db, OPENROUTESERVICE, "") == "skipped"
    assert await seed_api_key(db, OPENROUTESERVICE, None) == "skipped"
    assert await _row(db) is None

    await seed_from_env(db, {"OPENROUTESERVICE_API_KEY": f"  {KEY}\n"})
    assert await AppApiKey(db, OPENROUTESERVICE).get() == KEY
    first = await _row(db)
    assert first is not None

    # A restart with the same variable changes nothing.
    assert await seed_api_key(db, OPENROUTESERVICE, KEY) == "exists"
    # A different variable doesn't overwrite the connection (it may have been
    # changed at /admin); the log says so, without either key.
    await seed_from_env(db, {"OPENROUTESERVICE_API_KEY": OTHER_KEY})
    assert "seeded" in log.text and "differs" in log.text
    assert KEY not in log.text and OTHER_KEY not in log.text
    assert await AppApiKey(db, OPENROUTESERVICE).get() == KEY
    after = await _row(db)
    assert after is not None and after.id == first.id

    async with db.sessionmaker() as s:
        assert len(await app_connections.list_app_connections(s)) == 1


async def test_seed_survives_a_database_it_cannot_reach(log):
    unreachable = Database("postgresql+asyncpg://nobody:nothing@127.0.0.1:9/none")
    try:
        await seed_from_env(unreachable, {"OPENROUTESERVICE_API_KEY": KEY})
        assert "seed failed" in log.text and KEY not in log.text
        # The router treats an unreadable store as "no key" (straight-line fallback).
        assert await AppApiKey(unreachable, OPENROUTESERVICE).get() is None
    finally:
        await unreachable.dispose()
