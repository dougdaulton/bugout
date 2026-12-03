"""Bugout's running costs, declared in pyproject.toml and served by Sane's costs plugin."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sane_core.database import get_db
from sane_core.plugins import loader as plugin_loader
from sane_core.service_keys import ServiceKeyOwner, issue_service_key
from sane_plugin_costs import COSTS_READ, read_declaration
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from .conftest import BACKEND
from .test_api import client, demo_app  # noqa: F401  (fixtures; configure is in conftest)

pytestmark = pytest.mark.anyio

URL = "/api/v1/plugins/costs"

# What docs/Costs.md listed before the costs moved into pyproject.toml.
DECLARED = [
    "Hosting",
    "Domain bugout.report",
    "Email sign-in links",
    "Driving routes",
    "Google sign-in",
    "Public data feeds",
]


def test_the_declaration_is_valid() -> None:
    # A bad declaration fails the plugin at boot, so check the real file here.
    declaration = read_declaration(BACKEND / "pyproject.toml")
    assert [cost.name for cost in declaration.fixed] == DECLARED
    # Each amount is a placeholder estimate or a free service, and its note says which.
    for cost in declaration.fixed:
        assert cost.note and (cost.note.startswith("Placeholder.") or "Free" in cost.note)
    # $3.00 hosting a month plus $23.98 a year for the domain.
    assert (
        sum(cost.monthly_amount for cost in declaration.fixed)
        == Decimal("3.00") + Decimal("23.98") / 12
    )


async def test_the_costs_plugin_serves_bugouts_costs(demo_app, database_url) -> None:  # noqa: F811
    # Pinned in [tool.sane.plugins], so the plugin host loads it and mounts its route.
    status = plugin_loader.get_status("costs")
    assert status is not None and status.state.value == "loaded", status

    engine = create_async_engine(database_url, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def db() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session
            await session.commit()

    demo_app.dependency_overrides[get_db] = db
    try:
        async with sessions() as session:
            # Each reader gets its own app-owned key (here: Helm's).
            issued = await issue_service_key(
                session,
                owner=ServiceKeyOwner.app("helm"),
                name="Helm reads Bugout's costs",
                permissions=[COSTS_READ],
            )
            await session.commit()

        async with client(demo_app) as c:
            # A signed-in browser session is not a key.
            assert (await c.get(URL)).status_code == 401
            r = await c.get(URL, headers={"Authorization": f"Bearer {issued.raw_key}"})
    finally:
        demo_app.dependency_overrides.pop(get_db, None)
        await engine.dispose()

    assert r.status_code == 200, r.text
    body = r.json()
    assert [cost["name"] for cost in body["fixed"]] == DECLARED
    assert {cost["currency"] for cost in body["fixed"]} == {"USD"}
    # $3.00 + $23.98 / 12 = $4.998..., rounded to the cent once.
    assert Decimal(body["monthly_totals"]["USD"]) == Decimal("5.00")
    feeds = body["fixed"][-1]
    assert feeds["provider"] == "NIFC WFIGS, SREC, NWS, Nominatim"
    assert feeds["period"] == "monthly" and feeds["amount"] == "0"
