"""Bugout's tables on Sane: the bugout schema, the group and user links, UUIDv7 ids."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from sane_core.auth.service import create_user
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.adapters.sql.database import Database
from app.adapters.sql.groups import ensure_group
from app.adapters.sql.tables import LandmarkRow

from .conftest import fresh_postgres, migrate, needs_postgres, scratch_db_name

pytestmark = needs_postgres


def test_group_is_one_sane_tenant_and_landmarks_point_at_it(database_url):
    async def go() -> None:
        db = Database(database_url)
        try:
            async for s in db.session():
                first = await ensure_group(s, "bugout", "Bugout")
            async for s in db.session():
                assert await ensure_group(s, "bugout", "Bugout") == first  # found, not remade
                count = await s.scalar(
                    text("SELECT count(*) FROM sane.tenants WHERE slug = 'bugout'")
                )
                assert count == 1

            async for s in db.session():
                user = await create_user(s, email="pat@example.com", email_verified=True)
                mark = LandmarkRow(
                    user_id=user.id, tenant_id=first, persona_id="default",
                    name="Home", lat=47.6, lng=-117.4,
                )  # fmt: skip
                s.add(mark)
                await s.flush()
                assert uuid.UUID(mark.id).version == 7

            with pytest.raises(IntegrityError):  # no such Sane user: refused by the foreign key
                async for s in db.session():
                    s.add(
                        LandmarkRow(
                            user_id=str(uuid.uuid4()),
                            tenant_id=first,
                            persona_id="default",
                            name="Nobody's",
                            lat=0,
                            lng=0,
                        )  # fmt: skip
                    )

            with pytest.raises(IntegrityError):  # no such group: refused by the foreign key
                async for s in db.session():
                    s.add(
                        LandmarkRow(
                            user_id=user.id,
                            tenant_id=str(uuid.uuid4()),
                            persona_id="default",
                            name="Nowhere",
                            lat=0,
                            lng=0,
                        )  # fmt: skip
                    )
        finally:
            await db.dispose()

    asyncio.run(go())


def test_tables_live_in_the_bugout_schema(database_url):
    async def go() -> list[str]:
        engine = create_async_engine(database_url)
        async with engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'bugout' ORDER BY table_name"
                )
            )
            names = list(rows.scalars())
        await engine.dispose()
        return names

    # People, invites and sessions are Sane's (sane.users, sane.invites, ...).
    assert asyncio.run(go()) == ["alembic_version", "landmarks"]


def test_refuses_a_database_with_the_old_tables():
    url = fresh_postgres(os.environ["TEST_POSTGRES_URL"], scratch_db_name("bugout_old_layout_test"))

    async def old_layout() -> None:
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE public.landmarks (id text PRIMARY KEY)"))
        await engine.dispose()

    asyncio.run(old_layout())
    with pytest.raises(RuntimeError, match="import script"):
        migrate(url)
