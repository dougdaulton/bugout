"""Bugout's group: the Sane tenant that owns every landmark.

Standalone Bugout is one group. Its row lives in Sane's ``sane.tenants`` table,
and every landmark's ``tenant_id`` is a real foreign key to it. The row is made
on first use, so a fresh database needs no seeding step.
"""

from __future__ import annotations

from sane_core.demo import DEMO_GROUP_SLUG, DemoMark, DemoMarkKind
from sane_core.tenancy.models import Tenant
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .base import new_uuid


async def find_group(s: AsyncSession, slug: str) -> str | None:
    """The id of the group ``slug``, or None if there is no such group."""
    return await s.scalar(select(Tenant.id).where(Tenant.slug == slug))


async def find_demo_group(s: AsyncSession) -> str | None:
    """The id of Sane's demo group, or None before Sane's demo seed has run.

    That is the group Sane's seed made and marked as demo data
    (``demo_marks``), not just any group with the demo handle.
    """
    marked = (DemoMark.target_id == Tenant.id) & (DemoMark.kind == DemoMarkKind.GROUP)
    return await s.scalar(
        select(Tenant.id).join(DemoMark, marked).where(Tenant.slug == DEMO_GROUP_SLUG)
    )


async def ensure_group(s: AsyncSession, slug: str, display_name: str) -> str:
    """Return the id of the group ``slug``, creating it if it isn't there yet."""
    found = await find_group(s, slug)
    if found is not None:
        return found
    # Two workers starting at once both get here; the slug is unique, so one insert wins.
    await s.execute(
        insert(Tenant)
        .values(id=new_uuid(), slug=slug, display_name=display_name)
        .on_conflict_do_nothing(index_elements=[Tenant.slug])
    )
    await s.commit()
    group_id = await s.scalar(select(Tenant.id).where(Tenant.slug == slug))
    assert group_id is not None
    return group_id
