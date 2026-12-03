"""Idempotent seeder for the portfolio demo (DEMO=1 only). Fictional data."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.catalog import zone_by_id
from ...domain.demo import (
    DEMO_PENDING_INVITES,
    DEMO_SHARED_LANDMARKS,
    DEMO_USERS,
    DemoPlace,
)
from .base import utcnow
from .tables import InviteRow, LandmarkRow, UserRow


def _coords(p: DemoPlace) -> tuple[float, float]:
    z = zone_by_id(p.zone_id)
    return round(z.lat + p.d_lat, 6), round(z.lng + p.d_lng, 6)


async def seed_demo(s: AsyncSession, *, tenant_id: str, persona_id: str) -> bool:
    """Returns True if it seeded, False if the demo data was already there."""
    if await s.get(UserRow, "demo-admin") is not None:
        return False
    now = utcnow()

    def ago(days: int):
        return now - timedelta(days=days)

    for u in DEMO_USERS:
        s.add(
            UserRow(
                id=u.id,
                name=u.name,
                email=u.email,
                role=u.role,
                email_verified=ago(u.days_ago),
                created_at=ago(u.days_ago),
                updated_at=ago(u.days_ago),
            )
        )
    await s.flush()

    def landmark(user_id: str, p: DemoPlace, shared: bool, days: int) -> LandmarkRow:
        lat, lng = _coords(p)
        return LandmarkRow(
            user_id=user_id,
            tenant_id=tenant_id,
            persona_id=persona_id,
            name=p.name,
            kind=p.kind,
            lat=lat,
            lng=lng,
            notes=p.notes,
            shared=shared,
            created_at=ago(days),
            updated_at=ago(days),
        )

    for u in DEMO_USERS:
        for i, p in enumerate(u.places):
            s.add(landmark(u.id, p, False, max(0, u.days_ago - 1 - i)))
    for i, p in enumerate(DEMO_SHARED_LANDMARKS):
        s.add(landmark("demo-admin", p, True, 50 - i))
    for i, email in enumerate(DEMO_PENDING_INVITES):
        s.add(InviteRow(email=email, invited_by="demo-admin", created_at=ago(7 - i)))
    await s.flush()
    return True


async def demo_user_exists(s: AsyncSession, user_id: str) -> bool:
    return (await s.scalars(select(UserRow.id).where(UserRow.id == user_id))).first() is not None
