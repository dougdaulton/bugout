"""Admin: the invite allowlist, the member list and the app's service keys.

On a demo site, a Sane admin (``python -m app.cli admin grant EMAIL``) can also
flag a member "keep on demo reset", so the operator's own account comes
through every reset with its places and role. Every visitor is the demo
group's admin, so the group role alone isn't enough to set the flag.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sane_core.audit.service import record_audit
from sane_core.connections.models import Connection
from sane_core.demo import DemoMark, DemoMarkKind
from sqlalchemy import select

from ...adapters.sql import connections as app_connections
from ...adapters.sql.demo_seed import kept_user_ids, set_kept
from ...adapters.sql.members import SqlMemberRepository
from ...domain import views
from ...domain.errors import AdminRequired, NotFound, ValidationFailed
from ...domain.models import Principal
from ..deps import ContainerDep, CurrentUser, DbSession, GroupId, Invites, SaneUser

router = APIRouter(prefix="/admin", tags=["admin"])

# CustomApiKeyCredential's limit.
MAX_API_KEY_LENGTH = 2000


class InviteBody(BaseModel):
    email: str


class ApiKeyBody(BaseModel):
    apiKey: str  # noqa: N815  (the screens' camelCase)


class KeepBody(BaseModel):
    keep: bool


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
async def overview(
    admin: CurrentUser, invites: Invites, c: ContainerDep, user: SaneUser, s: DbSession
) -> dict[str, Any]:
    pending, members = await invites.overview(admin)
    out = views.admin_view(
        pending, members, c.settings.owner_email, signup_open=c.policy.open_signup
    )
    if c.settings.demo:
        kept = await kept_user_ids(s)
        out["demoKeep"] = {
            "canSet": user.is_sane_admin,
            "kept": sorted(m.id for m in members if m.id in kept),
        }
    return out


@router.put("/members/{user_id}/keep-on-demo-reset")
async def keep_on_demo_reset(
    user_id: str,
    body: KeepBody,
    admin: CurrentUser,
    user: SaneUser,
    s: DbSession,
    group: GroupId,
    c: ContainerDep,
) -> dict[str, Any]:
    """Flag a member to come through every demo reset (a Sane admin, on a demo site)."""
    _require_admin(admin)
    if not c.settings.demo:
        raise NotFound("Only a demo site resets")
    if not user.is_sane_admin:
        raise AdminRequired("Only a Sane admin can keep an account through demo resets")
    if await SqlMemberRepository(s, group).membership(user_id) is None:
        raise NotFound("No such member")
    demo_user = await s.scalar(
        select(DemoMark.id).where(DemoMark.kind == DemoMarkKind.USER, DemoMark.target_id == user_id)
    )
    if demo_user is not None:
        raise ValidationFailed("The demo's own accounts are always reset")
    await set_kept(s, user_id, body.keep, demo_group=group)
    await record_audit(
        s,
        action="bugout.demo_keep" if body.keep else "bugout.demo_unkeep",
        actor=user,
        tenant_id=group,
        target_kind="user",
        target_id=user_id,
    )
    return {"id": user_id, "keepOnDemoReset": body.keep}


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
