"""SQL implementations of the domain's repository ports."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.errors import NotFound
from ...domain.models import (
    Invite,
    Landmark,
    LandmarkDraft,
    Member,
    Principal,
    Role,
    Scope,
)
from .base import scope_to_tenant, utcnow
from .tables import InviteRow, LandmarkRow, UserRow


def _landmark(r: LandmarkRow) -> Landmark:
    return Landmark(
        id=r.id,
        user_id=r.user_id,
        name=r.name,
        kind=r.kind,  # type: ignore[arg-type]
        lat=r.lat,
        lng=r.lng,
        notes=r.notes,
        shared=r.shared,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _principal(r: UserRow) -> Principal:
    return Principal(id=r.id, email=r.email, name=r.name, image=r.image, role=r.role)  # type: ignore[arg-type]


def _invite(r: InviteRow) -> Invite:
    return Invite(
        id=r.id,
        email=r.email,
        invited_by=r.invited_by,
        accepted_at=r.accepted_at,
        accepted_by_user_id=r.accepted_by_user_id,
        created_at=r.created_at,
    )


class SqlLandmarkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def list_visible(self, scope: Scope) -> list[Landmark]:
        stmt = (
            scope_to_tenant(select(LandmarkRow), LandmarkRow, scope)
            .where(or_(LandmarkRow.user_id == scope.user_id, LandmarkRow.shared.is_(True)))
            .order_by(LandmarkRow.created_at)
        )
        return [_landmark(r) for r in (await self.s.scalars(stmt)).all()]

    async def get(self, scope: Scope, landmark_id: str) -> Landmark | None:
        stmt = scope_to_tenant(select(LandmarkRow), LandmarkRow, scope).where(
            LandmarkRow.id == landmark_id
        )
        row = (await self.s.scalars(stmt)).first()
        return _landmark(row) if row else None

    async def add(self, scope: Scope, draft: LandmarkDraft) -> Landmark:
        row = LandmarkRow(
            user_id=scope.user_id,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
            name=draft.name,
            kind=draft.kind,
            lat=draft.lat,
            lng=draft.lng,
            notes=draft.notes,
            shared=draft.shared,
        )
        self.s.add(row)
        await self.s.flush()
        await self.s.refresh(row)
        return _landmark(row)

    async def update(self, scope: Scope, landmark_id: str, changes: dict[str, Any]) -> Landmark:
        stmt = scope_to_tenant(select(LandmarkRow), LandmarkRow, scope).where(
            LandmarkRow.id == landmark_id
        )
        row = (await self.s.scalars(stmt)).first()
        if row is None:
            raise NotFound("Landmark not found")
        for key, value in changes.items():
            setattr(row, key, value)
        row.updated_at = utcnow()
        await self.s.flush()
        await self.s.refresh(row)
        return _landmark(row)

    async def delete(self, scope: Scope, landmark_id: str) -> None:
        await self.s.execute(
            delete(LandmarkRow).where(
                LandmarkRow.id == landmark_id,
                LandmarkRow.tenant_id == scope.tenant_id,
                LandmarkRow.persona_id == scope.persona_id,
            )
        )


class SqlMemberRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def get(self, user_id: str) -> Principal | None:
        row = await self.s.get(UserRow, user_id)
        return _principal(row) if row else None

    async def find_by_email(self, email: str) -> Principal | None:
        row = (await self.s.scalars(select(UserRow).where(UserRow.email == email))).first()
        return _principal(row) if row else None

    async def create(
        self, *, email: str, name: str | None, image: str | None, role: Role
    ) -> Principal:
        row = UserRow(email=email, name=name, image=image, role=role, email_verified=utcnow())
        self.s.add(row)
        await self.s.flush()
        return _principal(row)

    async def touch_profile(self, user_id: str, *, name: str | None, image: str | None) -> None:
        """Fill name/picture from the identity provider when we have none yet."""
        row = await self.s.get(UserRow, user_id)
        if row is None:
            return
        if name and not row.name:
            row.name = name
        if image and not row.image:
            row.image = image

    async def list_members(self) -> list[Member]:
        rows = (await self.s.scalars(select(UserRow).order_by(UserRow.created_at))).all()
        return [
            Member(
                id=r.id,
                email=r.email,
                name=r.name,
                role=r.role,  # type: ignore[arg-type]
                created_at=r.created_at,
            )
            for r in rows
        ]


class SqlInviteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    async def find_pending(self, email: str) -> Invite | None:
        stmt = select(InviteRow).where(InviteRow.email == email, InviteRow.accepted_at.is_(None))
        row = (await self.s.scalars(stmt)).first()
        return _invite(row) if row else None

    async def exists(self, email: str) -> bool:
        row = (await self.s.scalars(select(InviteRow.id).where(InviteRow.email == email))).first()
        return row is not None

    async def add(self, *, email: str, invited_by: str) -> Invite:
        row = InviteRow(email=email, invited_by=invited_by)
        self.s.add(row)
        await self.s.flush()
        return _invite(row)

    async def remove(self, invite_id: str) -> None:
        await self.s.execute(delete(InviteRow).where(InviteRow.id == invite_id))

    async def accept(self, invite_id: str, user_id: str) -> None:
        now: datetime = utcnow()
        await self.s.execute(
            update(InviteRow)
            .where(InviteRow.id == invite_id)
            .values(accepted_at=now, accepted_by_user_id=user_id)
        )

    async def list_all(self) -> list[Invite]:
        rows = (await self.s.scalars(select(InviteRow).order_by(InviteRow.created_at))).all()
        return [_invite(r) for r in rows]
