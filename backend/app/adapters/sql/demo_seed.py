"""Bugout's part of Sane's demo data (DEMO=1 only). Fictional data.

Sane's demo seed (``sane_core.demo.seed_demo``) makes the demo group and three
members of it; the first, ``demo@example.com``, is the group's admin and the
one Sane's one-click demo sign-in opens a session for. This seeder, registered
with Sane, adds Bugout's part: names and landmarks for those three, three more
fictional members (Sane users, marked as demo data) with theirs, the shared
landmarks and two pending invites.

Its ``wipe`` runs before Sane deletes the demo group on a reset, and removes
the demo landmarks first: ``landmarks.tenant_id`` won't let a group that
still owns rows be deleted.

Importing this module registers the seeder. It is Bugout's ``JOBS_MODULES``
entry (``app/sane_env.py``), so the two places that seed or reset import it:
Sane's CLI (``python -m app.cli demo seed|reset``) and Sane's job worker
(``python -m app.cli jobs worker``), which runs ``sane:demo_reset`` on
``DEMO_RESET_CRON``. The API itself never seeds or resets.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sane_core.auth.service import create_user
from sane_core.demo import DemoContext, DemoMark, DemoMarkKind, DemoScope, register_demo_seeder
from sane_core.tenancy.models import Membership as MembershipRow
from sane_core.users.service import update_profile
from sqlalchemy import delete, or_, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...domain.catalog import zone_by_id
from ...domain.demo import (
    DEMO_PENDING_INVITES,
    DEMO_SHARED_LANDMARKS,
    DEMO_USERS,
    DemoPlace,
)
from .base import utcnow
from .members import SqlInviteRepository, SqlMemberRepository
from .tables import LandmarkRow

NAMESPACE = "bugout"


def _coords(p: DemoPlace) -> tuple[float, float]:
    z = zone_by_id(p.zone_id)
    return round(z.lat + p.d_lat, 6), round(z.lng + p.d_lng, 6)


async def seed(s: AsyncSession, ctx: DemoContext) -> None:
    """Add Bugout's demo rows to Sane's demo group."""
    settings = get_settings()
    group_id, persona_id = ctx.group.id, settings.bugout_persona_id
    now = utcnow()

    def ago(days: int) -> datetime:
        return now - timedelta(days=days)

    members = SqlMemberRepository(s, group_id)
    user_ids: dict[str, str] = {}
    for i, u in enumerate(DEMO_USERS):
        if i < len(ctx.users):  # one of Sane's demo users: already a member
            user = ctx.users[i]
        else:
            user = await create_user(s, email=u.email, email_verified=True)
            s.add(DemoMark(kind=DemoMarkKind.USER, target_id=user.id))
        await update_profile(s, user, display_name=u.name)
        if user.id != ctx.owner.id:
            await members.add(user.id, u.role, invited_by=ctx.owner.id)
        user_ids[u.key] = user.id
    # Spread the join dates out, as a real group's would be.
    for u in DEMO_USERS:
        await s.execute(
            update(MembershipRow)
            .where(MembershipRow.tenant_id == group_id, MembershipRow.user_id == user_ids[u.key])
            .values(created_at=ago(u.days_ago))
        )

    def landmark(user_id: str, p: DemoPlace, shared: bool, days: int) -> LandmarkRow:
        lat, lng = _coords(p)
        return LandmarkRow(
            user_id=user_id,
            tenant_id=group_id,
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
            s.add(landmark(user_ids[u.key], p, False, max(0, u.days_ago - 1 - i)))
    for i, p in enumerate(DEMO_SHARED_LANDMARKS):
        s.add(landmark(ctx.owner.id, p, True, 50 - i))
    invites = SqlInviteRepository(s, group_id, timedelta(days=settings.invite_ttl_days))
    for email in DEMO_PENDING_INVITES:
        await invites.add(email=email, invited_by=ctx.owner.id)
    await s.flush()


async def wipe(s: AsyncSession, scope: DemoScope) -> None:
    """Remove the demo landmarks, so Sane can delete the demo users and group."""
    await s.execute(
        delete(LandmarkRow).where(
            or_(
                LandmarkRow.tenant_id.in_(scope.group_ids),
                LandmarkRow.user_id.in_(scope.user_ids),
            )
        ),
        execution_options={"synchronize_session": False},
    )


register_demo_seeder(NAMESPACE, seed, wipe=wipe)
