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

Kept accounts (flagged "keep on demo reset" by a Sane admin on the admin
screen, for the operator's own sign-in) come through a reset whole. Sane never
deletes an account it didn't mark as demo data, but Bugout's one group on a
demo site is the demo group, which a reset deletes and makes again. The flag
is a membership in a holding group (``KEEP_GROUP``; not demo data, as only
kept accounts are its members). ``wipe`` moves a kept account's landmarks
there and notes its role; ``seed`` puts the account back in the new demo
group with that role and moves its landmarks back.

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
from sane_core.tenancy.models import MembershipStatus, Tenant
from sane_core.users.service import update_profile
from sqlalchemy import delete, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ...config import get_settings
from ...domain.catalog import zone_by_id
from ...domain.demo import (
    DEMO_PENDING_INVITES,
    DEMO_SHARED_LANDMARKS,
    DEMO_USERS,
    DemoPlace,
)
from .base import new_uuid, utcnow
from .members import SqlInviteRepository, SqlMemberRepository, role_of
from .tables import LandmarkRow

NAMESPACE = "bugout"
# Where kept accounts' places and roles wait while a reset remakes the demo group.
KEEP_GROUP = "bugout-demo-kept"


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
    await _restore_kept(s, group_id)


async def _keep_group(s: AsyncSession) -> str:
    """The holding group's id, made if it isn't there (no commit: a reset is one transaction)."""
    await s.execute(
        insert(Tenant)
        .values(id=new_uuid(), slug=KEEP_GROUP, display_name="Kept on demo reset")
        .on_conflict_do_nothing(index_elements=[Tenant.slug])
    )
    found = await s.scalar(select(Tenant.id).where(Tenant.slug == KEEP_GROUP))
    assert found is not None
    return found


async def _kept_rows(s: AsyncSession, holding: str) -> list[MembershipRow]:
    return list(
        await s.scalars(
            select(MembershipRow).where(
                MembershipRow.tenant_id == holding,
                MembershipRow.status == MembershipStatus.APPROVED,
            )
        )
    )


async def kept_user_ids(s: AsyncSession) -> set[str]:
    """The accounts flagged "keep on demo reset"."""
    holding = await s.scalar(select(Tenant.id).where(Tenant.slug == KEEP_GROUP))
    if holding is None:
        return set()
    return {row.user_id for row in await _kept_rows(s, holding)}


async def set_kept(s: AsyncSession, user_id: str, keep: bool, *, demo_group: str) -> None:
    """Flag (or unflag) an account to come through every demo reset.

    The flag is a membership in the holding group; its role is the account's
    role in the demo group, so a reset gives that role back.
    """
    holding = await _keep_group(s)
    if keep:
        current = await SqlMemberRepository(s, demo_group).membership(user_id)
        await SqlMemberRepository(s, holding).add(user_id, current.role if current else "member")
    else:
        await s.execute(
            delete(MembershipRow).where(
                MembershipRow.tenant_id == holding, MembershipRow.user_id == user_id
            )
        )
    await s.flush()


async def _set_aside_kept(s: AsyncSession, scope: DemoScope) -> None:
    """Move kept accounts' demo-group landmarks into the holding group, with their roles."""
    holding = await s.scalar(select(Tenant.id).where(Tenant.slug == KEEP_GROUP))
    if holding is None or not scope.group_ids:
        return
    kept = [r for r in await _kept_rows(s, holding) if r.user_id not in scope.user_ids]
    if not kept:
        return
    ids = [r.user_id for r in kept]
    current = await s.scalars(
        select(MembershipRow).where(
            MembershipRow.tenant_id.in_(scope.group_ids),
            MembershipRow.user_id.in_(ids),
            MembershipRow.status == MembershipStatus.APPROVED,
        )
    )
    roles = {row.user_id: row.role_key for row in current}
    for row in kept:  # their role now, so the reset gives the same one back
        row.role_key = roles.get(row.user_id, row.role_key)
    await s.execute(
        update(LandmarkRow)
        .where(LandmarkRow.tenant_id.in_(scope.group_ids), LandmarkRow.user_id.in_(ids))
        .values(tenant_id=holding),
        execution_options={"synchronize_session": False},
    )
    await s.flush()


async def _restore_kept(s: AsyncSession, group_id: str) -> None:
    """Put kept accounts back in ``group_id``, with their roles and landmarks."""
    holding = await s.scalar(select(Tenant.id).where(Tenant.slug == KEEP_GROUP))
    if holding is None:
        return
    members = SqlMemberRepository(s, group_id)
    for row in await _kept_rows(s, holding):
        await members.add(row.user_id, role_of(row.role_key))
    await s.execute(
        update(LandmarkRow).where(LandmarkRow.tenant_id == holding).values(tenant_id=group_id),
        execution_options={"synchronize_session": False},
    )
    await s.flush()


async def wipe(s: AsyncSession, scope: DemoScope) -> None:
    """Remove the demo landmarks, so Sane can delete the demo users and group.

    Kept accounts' landmarks and roles are set aside first, and come back in
    ``seed``.
    """
    await _set_aside_kept(s, scope)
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
