"""SQL implementation of the landmark port (members and invites: ``members.py``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.errors import NotFound
from ...domain.models import Landmark, LandmarkDraft, Scope
from .base import scope_to_tenant, utcnow
from .tables import LandmarkRow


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
            raise NotFound("Landmark not found", key="bugout.error.landmark_not_found")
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
