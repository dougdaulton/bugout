"""Tenant isolation: one group's landmarks never reach another group.

Run on their own by the "Tenant isolation" CI job (`pytest -m isolation`,
from Sane's tenant-isolation workflow), and by the full backend job too.

Standalone Bugout is one group, so these probes work on the SQL repository
with two real ``sane.tenants`` rows. A probe through the HTTP API, with a
member of each group signed in, waits until members are Sane users with
memberships (``api/deps.py::tenant_scope``).
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.adapters.sql.database import Database
from app.adapters.sql.groups import ensure_group
from app.adapters.sql.repositories import SqlLandmarkRepository
from app.adapters.sql.tables import LandmarkRow, UserRow
from app.domain.errors import NotFound
from app.domain.models import LandmarkDraft, Scope

from .conftest import needs_postgres

pytestmark = [needs_postgres, pytest.mark.isolation]

PERSONA = "default"


def _draft(name: str, *, shared: bool) -> LandmarkDraft:
    return LandmarkDraft(
        name=name, kind="home", lat=47.6, lng=-117.4, notes="private note", shared=shared
    )


async def _two_groups(db: Database) -> tuple[Scope, Scope, str]:
    """Group A with a member who owns a shared landmark; group B with its own member."""
    async for s in db.session():
        group_a = await ensure_group(s, "isolation-a", "Isolation A")
        group_b = await ensure_group(s, "isolation-b", "Isolation B")
    async for s in db.session():
        ann = UserRow(email="ann@example.com", role="member")
        bob = UserRow(email="bob@example.com", role="member")
        s.add_all([ann, bob])
        await s.flush()
        scope_a = Scope(user_id=ann.id, tenant_id=group_a, persona_id=PERSONA)
        scope_b = Scope(user_id=bob.id, tenant_id=group_b, persona_id=PERSONA)
        mark = await SqlLandmarkRepository(s).add(scope_a, _draft("Ann's home", shared=True))
    return scope_a, scope_b, mark.id


def test_other_group_cannot_list_or_read_a_shared_landmark(database_url):
    async def go() -> None:
        db = Database(database_url)
        try:
            scope_a, scope_b, mark_id = await _two_groups(db)
            async for s in db.session():
                repo = SqlLandmarkRepository(s)
                assert [m.id for m in await repo.list_visible(scope_a)] == [mark_id]
                assert await repo.list_visible(scope_b) == []
                assert await repo.get(scope_b, mark_id) is None
                # The same user id in the other group sees nothing either.
                same_user = Scope(scope_a.user_id, scope_b.tenant_id, PERSONA)
                assert await repo.list_visible(same_user) == []
                assert await repo.get(same_user, mark_id) is None
        finally:
            await db.dispose()

    asyncio.run(go())


def test_other_group_cannot_change_or_delete_a_landmark(database_url):
    async def go() -> None:
        db = Database(database_url)
        try:
            scope_a, scope_b, mark_id = await _two_groups(db)
            async for s in db.session():
                repo = SqlLandmarkRepository(s)
                with pytest.raises(NotFound):
                    await repo.update(scope_b, mark_id, {"name": "Taken"})
                await repo.delete(scope_b, mark_id)
            async for s in db.session():
                row = await s.scalar(select(LandmarkRow).where(LandmarkRow.id == mark_id))
                assert row is not None, "another group's delete removed the row"
                assert row.name == "Ann's home"
                assert row.tenant_id == scope_a.tenant_id
        finally:
            await db.dispose()

    asyncio.run(go())


def test_other_persona_in_the_same_group_sees_nothing(database_url):
    async def go() -> None:
        db = Database(database_url)
        try:
            scope_a, _, mark_id = await _two_groups(db)
            other = Scope(scope_a.user_id, scope_a.tenant_id, "elsewhere")
            async for s in db.session():
                repo = SqlLandmarkRepository(s)
                assert await repo.list_visible(other) == []
                assert await repo.get(other, mark_id) is None
        finally:
            await db.dispose()

    asyncio.run(go())
