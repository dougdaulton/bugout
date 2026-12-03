"""Members and invites of Bugout's group, on Sane's tenancy tables.

A member is a Sane user (``sane.users``) with a membership in Bugout's group
(``sane.memberships``); their role there (Sane's ``admin`` or ``member``) is
their Bugout role. An invite is a Sane group invite (``sane.invites``).

Bugout's invites are pre-approvals: nothing is emailed. The person signs in
with Google or an emailed link at that address (Sane's sign-up gate admits an
address holding an open invite), and Bugout claims the invite on their first
visit (``AccessService.join``). Sane's own ``accept_invite`` needs the raw
token from the invite link; a proved email is the proof Sane's gate already
accepts, so ``claim`` matches on the address instead.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta

from sane_core.access.registry import ADMIN_ROLE
from sane_core.auth.models import User
from sane_core.tenancy import groups as svc
from sane_core.tenancy.groups import GroupError
from sane_core.tenancy.models import Invite as InviteRow
from sane_core.tenancy.models import Membership as MembershipRow
from sane_core.tenancy.models import MembershipStatus
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.models import Invite, Member, Membership, Role


def role_of(role_key: str) -> Role:
    """Sane's role as Bugout's: admins are admins, every other role is a member."""
    return "admin" if role_key == ADMIN_ROLE else "member"


def _invite(r: InviteRow) -> Invite:
    return Invite(
        id=r.id,
        email=r.email,
        invited_by=r.invited_by_id,
        role=role_of(r.role_key),
        created_at=r.created_at,
    )


class SqlMemberRepository:
    def __init__(self, session: AsyncSession, group_id: str) -> None:
        self.s = session
        self.group_id = group_id

    async def _row(self, user_id: str) -> MembershipRow | None:
        return await svc.get_membership(self.s, user_id=user_id, tenant_id=self.group_id)

    async def membership(self, user_id: str) -> Membership | None:
        row = await self._row(user_id)
        if row is None:
            return None
        return Membership(role=role_of(row.role_key), status=row.status)  # type: ignore[arg-type]

    async def add(self, user_id: str, role: Role, *, invited_by: str | None = None) -> None:
        await svc.sync_roles(self.s)  # memberships point at sane.roles
        row = await self._row(user_id)
        if row is None:
            row = MembershipRow(user_id=user_id, tenant_id=self.group_id)
            self.s.add(row)
        row.role_key = role
        row.status = MembershipStatus.APPROVED
        row.invited_by_id = invited_by
        await self.s.flush()

    def _members(self):
        return (
            select(MembershipRow, User)
            .join(User, User.id == MembershipRow.user_id)
            .where(
                MembershipRow.tenant_id == self.group_id,
                MembershipRow.status == MembershipStatus.APPROVED,
                User.deleted_at.is_(None),
            )
        )

    @staticmethod
    def _member(m: MembershipRow, u: User) -> Member:
        return Member(
            id=u.id,
            email=u.email,
            name=u.display_name,
            role=role_of(m.role_key),
            created_at=m.created_at,
        )

    async def find_by_email(self, email: str) -> Member | None:
        found = (
            await self.s.execute(self._members().where(func.lower(User.email) == email))
        ).first()
        return self._member(*found) if found else None

    async def list_members(self) -> list[Member]:
        rows = await self.s.execute(self._members().order_by(MembershipRow.created_at))
        return [self._member(m, u) for m, u in rows.all()]


class SqlInviteRepository:
    def __init__(self, session: AsyncSession, group_id: str, ttl: timedelta) -> None:
        self.s = session
        self.group_id = group_id
        self.ttl = ttl

    def _open(self, email: str | None = None):
        stmt = select(InviteRow).where(
            InviteRow.tenant_id == self.group_id,
            InviteRow.accepted_at.is_(None),
            InviteRow.revoked_at.is_(None),
            InviteRow.expires_at > datetime.now(UTC),
        )
        return stmt if email is None else stmt.where(InviteRow.email == email)

    async def claim(self, email: str, user_id: str) -> Invite | None:
        row = (
            await self.s.scalars(self._open(email).order_by(InviteRow.created_at.desc()))
        ).first()
        if row is None:
            return None
        row.accepted_at = datetime.now(UTC)
        row.accepted_by_id = user_id
        await self.s.flush()
        return _invite(row)

    async def exists(self, email: str) -> bool:
        return bool(await self.s.scalar(select(self._open(email).exists())))

    async def add(self, *, email: str, invited_by: str) -> Invite:
        inviter = await self.s.get(User, invited_by)
        assert inviter is not None  # the signed-in admin
        await svc.sync_roles(self.s)  # invites point at sane.roles
        issued = await svc.create_invite(
            self.s,
            tenant_id=self.group_id,
            email=email,
            role_key="member",
            invited_by=inviter,
            ttl=self.ttl,
        )
        return _invite(issued.invite)

    async def remove(self, invite_id: str) -> None:
        # Not one of this group's open invites: nothing to remove.
        with contextlib.suppress(GroupError):
            await svc.revoke_invite(self.s, tenant_id=self.group_id, invite_id=invite_id)

    async def list_open(self) -> list[Invite]:
        rows = await self.s.scalars(self._open().order_by(InviteRow.created_at))
        return [_invite(r) for r in rows.all()]
