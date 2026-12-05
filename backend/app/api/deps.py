"""Request dependencies: DB session, the signed-in member, the tenant scope, services.

Who is signed in is Sane's answer (``sane_core.auth.deps.get_current_user``,
from Sane's session cookie). Whether they may use Bugout, and as what, is
their membership in Bugout's group (``AccessService.join``); the tenant scope
is that group.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from sane_core.auth.deps import SESSION_COOKIE_NAME, get_current_user
from sane_core.auth.models import User
from sane_core.demo import DemoNotSeededError
from sqlalchemy.ext.asyncio import AsyncSession

from ..adapters.sql.members import SqlInviteRepository, SqlMemberRepository
from ..adapters.sql.repositories import SqlLandmarkRepository
from ..domain.access import AccessService, InviteService
from ..domain.hazards import (
    AlertService,
    FeedRouteCheck,
    GeocodeService,
    MapDataService,
    RouteDangerService,
)
from ..domain.landmarks import LandmarkService
from ..domain.models import Account, Principal, Scope
from ..domain.ports import HazardFeed, RouteCheck
from ..domain.replay import LAST_STEP, ReplayHazards
from ..domain.simulation import SimulatedHazards, home_anchor
from .container import Container


def container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(container)]


async def db_session(c: ContainerDep) -> AsyncIterator[AsyncSession]:
    async for s in c.db.session():
        yield s


# scope="function" (as Sane's own DbSession): the commit runs before the
# response is sent, so a failed write is never answered with a 2xx, and a
# member who just joined is saved before their next request.
DbSession = Annotated[AsyncSession, Depends(db_session, scope="function")]


async def group_id(c: ContainerDep) -> str:
    """Bugout's group: the Sane group whose members use this Bugout."""
    return await c.group_id()


GroupId = Annotated[str, Depends(group_id)]


def member_repository(s: DbSession, group: GroupId) -> SqlMemberRepository:
    return SqlMemberRepository(s, group)


def invite_repository(c: ContainerDep, s: DbSession, group: GroupId) -> SqlInviteRepository:
    return SqlInviteRepository(s, group, timedelta(days=c.settings.invite_ttl_days))


Members = Annotated[SqlMemberRepository, Depends(member_repository)]
InviteRepo = Annotated[SqlInviteRepository, Depends(invite_repository)]

# The signed-in Sane user; 401 (not_authenticated) without a valid session.
SaneUser = Annotated[User, Depends(get_current_user)]


async def current_member(
    c: ContainerDep, user: SaneUser, members: Members, invites: InviteRepo
) -> Principal:
    """The signed-in user as a member of Bugout's group (joining it if they may).

    403 ``not_a_member`` for an account that isn't a member and may not join.
    """
    account = Account(
        id=user.id,
        email=user.email,
        name=user.display_name,
        email_verified=user.email_verified_at is not None,
    )
    return await AccessService(members, invites, c.policy).join(account)


CurrentUser = Annotated[Principal, Depends(current_member)]


async def tenant_scope(c: ContainerDep, user: CurrentUser, group: GroupId) -> Scope:
    """Bugout's group, under one persona, for a member of it.

    Membership is checked by ``current_member``; Sane's ``get_tenant_scope``
    would need Sane's tenancy firewall and persona rows, which Bugout's one
    group doesn't use.
    """
    return Scope(user_id=user.id, tenant_id=group, persona_id=c.settings.bugout_persona_id)


TenantScope = Annotated[Scope, Depends(tenant_scope)]


SIMULATED_VIEW = "simulated"
REPLAY_VIEW = "replay"


def layer_view(c: ContainerDep, view: Annotated[str | None, Query(max_length=20)] = None) -> str:
    """Which layers to serve: ``?view=simulated`` or ``?view=replay`` on a site that
    offers them; anywhere else (or for any other value) the live layers."""
    if c.simulates and view in (SIMULATED_VIEW, REPLAY_VIEW):
        return view
    return "live"


LayerView = Annotated[str, Depends(layer_view)]


def wants_simulation(view: LayerView) -> bool:
    """Whether the layers are the demo's own (Simulate or Replay), not the live feeds."""
    return view != "live"


Simulated = Annotated[bool, Depends(wants_simulation)]


async def _caller_home(c: Container, request: Request) -> tuple[float, float] | None:
    """The signed-in caller's own first home, or None (signed out, no home, not seeded).

    Read only for the Simulate view, which places the made-up fire around it.
    """
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    home: tuple[float, float] | None = None
    try:
        group = await c.group_id()
        async for s in c.db.session():
            user = await get_current_user(s, token)
            scope = Scope(user_id=user.id, tenant_id=group, persona_id=c.settings.bugout_persona_id)
            home = home_anchor(await SqlLandmarkRepository(s).list_visible(scope), user.id)
    except (HTTPException, DemoNotSeededError):
        return None
    return home


async def hazard_feed(
    c: ContainerDep,
    request: Request,
    view: LayerView,
    step: Annotated[int, Query(ge=0, le=LAST_STEP)] = 0,
) -> HazardFeed:
    """The live layers; on a demo, the made-up fire placed around the caller's home,
    or one ``step`` of the Old Trails replay."""
    if view == REPLAY_VIEW:
        return ReplayHazards(step)
    if view == SIMULATED_VIEW:
        return await SimulatedHazards.around(c.fire_sim, await _caller_home(c, request))
    return c.hazards


Hazards = Annotated[HazardFeed, Depends(hazard_feed)]


def route_checker(c: ContainerDep, hazards: Hazards, simulated: Simulated) -> RouteCheck:
    return FeedRouteCheck(hazards) if simulated else c.route_check


def landmark_service(s: DbSession, hazards: Hazards) -> LandmarkService:
    return LandmarkService(SqlLandmarkRepository(s), hazards)


Landmarks = Annotated[LandmarkService, Depends(landmark_service)]


def route_danger_service(
    c: ContainerDep,
    landmarks: Landmarks,
    check: Annotated[RouteCheck, Depends(route_checker)],
) -> RouteDangerService:
    return RouteDangerService(landmarks, c.router, check)


def invite_service(members: Members, invites: InviteRepo) -> InviteService:
    return InviteService(members, invites)


RouteDanger = Annotated[RouteDangerService, Depends(route_danger_service)]
Invites = Annotated[InviteService, Depends(invite_service)]


def map_data_service(hazards: Hazards) -> MapDataService:
    return MapDataService(hazards)


def alert_service(c: ContainerDep) -> AlertService:
    return AlertService(c.alerts)


def geocode_service(c: ContainerDep) -> GeocodeService:
    return GeocodeService(c.geocoder)


MapData = Annotated[MapDataService, Depends(map_data_service)]
Alerts = Annotated[AlertService, Depends(alert_service)]
Geocode = Annotated[GeocodeService, Depends(geocode_service)]
