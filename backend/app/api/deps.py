"""Request dependencies: DB session, the signed-in principal, the tenant scope, services."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..adapters.sql.auth_store import MagicLinkStore, SessionStore
from ..adapters.sql.repositories import (
    SqlInviteRepository,
    SqlLandmarkRepository,
    SqlMemberRepository,
)
from ..domain.access import AccessService, InviteService
from ..domain.errors import NotAuthenticated
from ..domain.hazards import AlertService, GeocodeService, MapDataService, RouteDangerService
from ..domain.landmarks import LandmarkService
from ..domain.models import Principal, Scope
from .container import Container


def container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(container)]


async def db_session(c: ContainerDep) -> AsyncIterator[AsyncSession]:
    async for s in c.db.session():
        yield s


DbSession = Annotated[AsyncSession, Depends(db_session)]


def session_store(c: ContainerDep, s: DbSession) -> SessionStore:
    return SessionStore(s, timedelta(days=c.settings.session_ttl_days))


def magic_links(c: ContainerDep, s: DbSession) -> MagicLinkStore:
    return MagicLinkStore(s, timedelta(minutes=c.settings.magic_link_minutes))


Sessions = Annotated[SessionStore, Depends(session_store)]
MagicLinks = Annotated[MagicLinkStore, Depends(magic_links)]


async def optional_user(request: Request, c: ContainerDep, sessions: Sessions) -> Principal | None:
    return await sessions.resolve(request.cookies.get(c.settings.session_cookie_name))


async def current_user(user: Annotated[Principal | None, Depends(optional_user)]) -> Principal:
    if user is None:
        raise NotAuthenticated("Sign in first")
    return user


CurrentUser = Annotated[Principal, Depends(current_user)]


async def tenant_scope(c: ContainerDep, user: CurrentUser) -> Scope:
    """Standalone: every member lives in Bugout's one group, under one persona.

    The group is a real ``sane.tenants`` row. Once members are Sane users with
    memberships, this comes from ``sane_core.tenancy.get_tenant_scope`` instead.
    """
    return Scope(
        user_id=user.id,
        tenant_id=await c.group_id(),
        persona_id=c.settings.bugout_persona_id,
    )


TenantScope = Annotated[Scope, Depends(tenant_scope)]


def landmark_service(c: ContainerDep, s: DbSession) -> LandmarkService:
    return LandmarkService(SqlLandmarkRepository(s), c.hazards)


Landmarks = Annotated[LandmarkService, Depends(landmark_service)]


def route_danger_service(c: ContainerDep, landmarks: Landmarks) -> RouteDangerService:
    return RouteDangerService(landmarks, c.router, c.route_check)


def access_service(c: ContainerDep, s: DbSession) -> AccessService:
    return AccessService(SqlMemberRepository(s), SqlInviteRepository(s), c.policy)


def invite_service(s: DbSession) -> InviteService:
    return InviteService(SqlMemberRepository(s), SqlInviteRepository(s))


RouteDanger = Annotated[RouteDangerService, Depends(route_danger_service)]
Access = Annotated[AccessService, Depends(access_service)]
Invites = Annotated[InviteService, Depends(invite_service)]


def map_data_service(c: ContainerDep) -> MapDataService:
    return MapDataService(c.hazards)


def alert_service(c: ContainerDep) -> AlertService:
    return AlertService(c.alerts)


def geocode_service(c: ContainerDep) -> GeocodeService:
    return GeocodeService(c.geocoder)


MapData = Annotated[MapDataService, Depends(map_data_service)]
Alerts = Annotated[AlertService, Depends(alert_service)]
Geocode = Annotated[GeocodeService, Depends(geocode_service)]
