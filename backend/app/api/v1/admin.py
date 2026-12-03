"""Admin: the invite allowlist and the member list."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel

from ...domain import views
from ..deps import ContainerDep, CurrentUser, Invites

router = APIRouter(prefix="/admin", tags=["admin"])


class InviteBody(BaseModel):
    email: str


@router.get("")
async def overview(admin: CurrentUser, invites: Invites, c: ContainerDep) -> dict[str, Any]:
    pending, members = await invites.overview(admin)
    return views.admin_view(pending, members, c.settings.owner_email)


@router.post("/invites", status_code=201)
async def add_invite(
    body: InviteBody, admin: CurrentUser, invites: Invites, response: Response
) -> dict[str, Any]:
    invite = await invites.add(admin, body.email)
    if invite is None:
        response.status_code = 200
        return {"added": False}
    return {"added": True, "id": invite.id, "email": invite.email}


@router.delete("/invites/{invite_id}", status_code=204)
async def remove_invite(invite_id: str, admin: CurrentUser, invites: Invites) -> Response:
    await invites.remove(admin, invite_id)
    return Response(status_code=204)
