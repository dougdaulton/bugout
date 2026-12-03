"""Admin: the invite allowlist, the member list and the app's service keys."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sane_core.connections.models import Connection

from ...adapters.sql import connections as app_connections
from ...domain import views
from ...domain.errors import AdminRequired, NotFound, ValidationFailed
from ...domain.models import Principal
from ..deps import ContainerDep, CurrentUser, DbSession, Invites, SaneUser

router = APIRouter(prefix="/admin", tags=["admin"])

# CustomApiKeyCredential's limit.
MAX_API_KEY_LENGTH = 2000


class InviteBody(BaseModel):
    email: str


class ApiKeyBody(BaseModel):
    apiKey: str  # noqa: N815  (the screens' camelCase)


def _require_admin(principal: Principal) -> None:
    if not principal.is_admin:
        raise AdminRequired("Admins only")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _connection_view(
    name: str, label: str, row: Connection | None, seed_env: str | None
) -> dict[str, Any]:
    """A connection as the admin screen shows it: never the key."""
    return {
        "name": name,
        "label": label,
        "type": row.provider_type.value if row else app_connections.API_KEY_TYPE.value,
        "configured": row is not None,
        "health": row.health_status.value if row else None,
        "lastUsedAt": _iso(row.last_used_at) if row else None,
        "updatedAt": _iso(row.updated_at) if row else None,
        "seedEnv": seed_env,
        "editable": seed_env is not None,
    }


@router.get("")
async def overview(admin: CurrentUser, invites: Invites, c: ContainerDep) -> dict[str, Any]:
    pending, members = await invites.overview(admin)
    return views.admin_view(
        pending, members, c.settings.owner_email, signup_open=c.policy.open_signup
    )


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


@router.get("/connections")
async def list_connections(admin: CurrentUser, s: DbSession) -> dict[str, Any]:
    """The app's Sane Connections (owner ``app:bugout``): each known key, then any other."""
    _require_admin(admin)
    rows = await app_connections.list_app_connections(s)
    known = {
        (r.provider_type, r.name): r
        for r in rows
        if r.provider_type == app_connections.API_KEY_TYPE
    }
    out = [
        _connection_view(
            slot.name,
            slot.label,
            known.get((app_connections.API_KEY_TYPE, slot.name)),
            slot.env,
        )
        for slot in app_connections.KEY_SLOTS.values()
    ]
    slot_names = set(app_connections.KEY_SLOTS)
    out += [
        _connection_view(r.name, r.name, r, None)
        for r in rows
        if not (r.provider_type == app_connections.API_KEY_TYPE and r.name in slot_names)
    ]
    return {"connections": out}


@router.put("/connections/{name}")
async def set_connection_key(
    name: str, body: ApiKeyBody, admin: CurrentUser, user: SaneUser, s: DbSession
) -> dict[str, Any]:
    """Create or replace one of the app's keys (encrypted by Sane, audited)."""
    _require_admin(admin)
    slot = app_connections.KEY_SLOTS.get(name)
    if slot is None:
        raise NotFound("No such service key")
    api_key = body.apiKey.strip()
    if not api_key or len(api_key) > MAX_API_KEY_LENGTH:
        raise ValidationFailed("Paste the whole key")
    row = await app_connections.set_api_key(s, slot.name, api_key, actor=user)
    return _connection_view(slot.name, slot.label, row, slot.env)
