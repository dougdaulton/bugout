"""Test doubles for the domain's ports. Coordinates are fictional test shapes."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from app.domain.geo import annotate_evac
from app.domain.models import (
    GeoCandidate,
    Invite,
    Landmark,
    LandmarkDraft,
    Member,
    Membership,
    Role,
    RouteResult,
    Scope,
)


def square(lng: float, lat: float, half: float) -> dict[str, Any]:
    ring = [
        [lng - half, lat - half],
        [lng + half, lat - half],
        [lng + half, lat + half],
        [lng - half, lat + half],
        [lng - half, lat - half],
    ]
    return {"type": "Polygon", "coordinates": [ring]}


# A Level 3 zone around (-117.40, 47.66) and a Level 1 zone around (-117.20, 47.70).
EVAC = annotate_evac(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": square(-117.40, 47.66, 0.02),
                "properties": {"EvacLevel": "03", "IncidentName": "Test Ridge Fire"},
            },
            {
                "type": "Feature",
                "geometry": square(-117.20, 47.70, 0.02),
                "properties": {"EvacLevel": "01", "BoundaryDesc": "North Valley"},
            },
            {
                "type": "Feature",
                "geometry": square(-117.00, 47.90, 0.02),
                "properties": {"EvacLevel": "100", "IncidentName": "All clear"},
            },
        ],
    }
)
PERIMETERS = {
    "type": "FeatureCollection",
    "features": [
        {"type": "Feature", "geometry": square(-117.30, 47.68, 0.01), "properties": {}},
    ],
}
LOCATIONS = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-117.3, 47.68]},
            "properties": {"IncidentName": "Test Ridge"},
        },
    ],
}


class FakeHazards:
    def __init__(self, *, fail: set[str] | None = None) -> None:
        self.fail = fail or set()

    async def _maybe(self, name: str, value: dict[str, Any]) -> dict[str, Any]:
        if name in self.fail:
            raise RuntimeError(f"{name} down")
        return value

    async def evac_zones(self):
        return await self._maybe("evac", EVAC)

    async def fire_perimeters(self):
        return await self._maybe("perims", PERIMETERS)

    async def fire_locations(self):
        return await self._maybe("locs", LOCATIONS)


class FakeAlerts:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def active_alerts(self, lat: float, lng: float) -> list[dict[str, Any]]:
        if self.fail:
            raise RuntimeError("NWS HTTP 503")
        return [
            {
                "id": "a1",
                "geometry": None,
                "properties": {"event": "Heat Advisory", "severity": "Minor", "areaDesc": "Test"},
            },
            {
                "id": "a2",
                "geometry": square(lng, lat, 0.1),
                "properties": {
                    "event": "Red Flag Warning",
                    "severity": "Severe",
                    "headline": "Red flag",
                    "expires": "2026-12-03T00:00:00Z",
                },
            },
        ]


class FakeGeocoder:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    async def search(self, query: str) -> list[GeoCandidate]:
        if self.fail:
            raise RuntimeError("Nominatim HTTP 500")
        return [GeoCandidate(label=f"{query}, Spokane, WA", lat=47.66, lng=-117.42)]


class FakeRouter:
    def __init__(self, route: RouteResult | None = None, fail: bool = False) -> None:
        self.route = route
        self.fail = fail

    async def driving_route(self, origin, dest):
        if self.fail:
            raise RuntimeError("ORS HTTP 500")
        return self.route


class MemoryLandmarks:
    def __init__(self) -> None:
        self.rows: dict[str, tuple[Scope, Landmark]] = {}

    def _in(self, scope: Scope, row_scope: Scope) -> bool:
        return (scope.tenant_id, scope.persona_id) == (row_scope.tenant_id, row_scope.persona_id)

    async def list_visible(self, scope: Scope) -> list[Landmark]:
        return [
            lm
            for s, lm in self.rows.values()
            if self._in(scope, s) and (lm.user_id == scope.user_id or lm.shared)
        ]

    async def get(self, scope: Scope, landmark_id: str) -> Landmark | None:
        hit = self.rows.get(landmark_id)
        return hit[1] if hit and self._in(scope, hit[0]) else None

    async def add(self, scope: Scope, draft: LandmarkDraft) -> Landmark:
        now = datetime.now(UTC)
        lm = Landmark(
            id=str(uuid.uuid4()),
            user_id=scope.user_id,
            name=draft.name,
            kind=draft.kind,
            lat=draft.lat,
            lng=draft.lng,
            notes=draft.notes,
            shared=draft.shared,
            created_at=now,
            updated_at=now,
        )
        self.rows[lm.id] = (scope, lm)
        return lm

    async def update(self, scope: Scope, landmark_id: str, changes: dict[str, Any]) -> Landmark:
        s, lm = self.rows[landmark_id]
        lm = replace(lm, **changes)
        self.rows[landmark_id] = (s, lm)
        return lm

    async def delete(self, scope: Scope, landmark_id: str) -> None:
        self.rows.pop(landmark_id, None)


class MemoryMembers:
    """Bugout's group: memberships plus the accounts' emails and names."""

    def __init__(self) -> None:
        self.rows: dict[str, tuple[Membership, Member]] = {}
        self.accounts: dict[str, tuple[str | None, str | None]] = {}

    def know(self, user_id: str, email: str | None, name: str | None = None) -> None:
        """Record an account (Sane's users table, in the real thing)."""
        self.accounts[user_id] = (email, name)

    async def membership(self, user_id: str) -> Membership | None:
        hit = self.rows.get(user_id)
        return hit[0] if hit else None

    async def add(self, user_id: str, role: Role, *, invited_by: str | None = None) -> None:
        email, name = self.accounts.get(user_id, (None, None))
        self.rows[user_id] = (
            Membership(role=role, status="approved"),
            Member(id=user_id, email=email, name=name, role=role),
        )

    def remove(self, user_id: str) -> None:
        m, member = self.rows[user_id]
        self.rows[user_id] = (Membership(role=m.role, status="removed"), member)

    def _approved(self) -> list[Member]:
        return [mb for m, mb in self.rows.values() if m.status == "approved"]

    async def find_by_email(self, email: str) -> Member | None:
        return next((m for m in self._approved() if m.email == email), None)

    async def list_members(self) -> list[Member]:
        return self._approved()


class MemoryInvites:
    def __init__(self) -> None:
        self.rows: dict[str, Invite] = {}
        self.claimed: dict[str, str] = {}  # invite id -> user id

    def _open(self) -> list[Invite]:
        return [i for i in self.rows.values() if i.id not in self.claimed]

    async def claim(self, email: str, user_id: str) -> Invite | None:
        inv = next((i for i in reversed(self._open()) if i.email == email), None)
        if inv is not None:
            self.claimed[inv.id] = user_id
        return inv

    async def exists(self, email: str) -> bool:
        return any(i.email == email for i in self._open())

    async def add(self, *, email: str, invited_by: str) -> Invite:
        inv = Invite(id=str(uuid.uuid4()), email=email, invited_by=invited_by)
        self.rows[inv.id] = inv
        return inv

    async def remove(self, invite_id: str) -> None:
        self.rows.pop(invite_id, None)

    async def list_open(self) -> list[Invite]:
        return self._open()
