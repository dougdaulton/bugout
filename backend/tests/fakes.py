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
    Principal,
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
    def __init__(self) -> None:
        self.rows: dict[str, Principal] = {}

    async def get(self, user_id: str) -> Principal | None:
        return self.rows.get(user_id)

    async def find_by_email(self, email: str) -> Principal | None:
        return next((p for p in self.rows.values() if p.email == email), None)

    async def create(
        self, *, email: str, name: str | None, image: str | None, role: Role
    ) -> Principal:
        p = Principal(id=str(uuid.uuid4()), email=email, name=name, image=image, role=role)
        self.rows[p.id] = p
        return p

    async def list_members(self) -> list[Member]:
        return [
            Member(id=p.id, email=p.email, name=p.name, role=p.role) for p in self.rows.values()
        ]


class MemoryInvites:
    def __init__(self) -> None:
        self.rows: dict[str, Invite] = {}

    async def find_pending(self, email: str) -> Invite | None:
        return next(
            (i for i in self.rows.values() if i.email == email and i.accepted_at is None), None
        )

    async def exists(self, email: str) -> bool:
        return any(i.email == email for i in self.rows.values())

    async def add(self, *, email: str, invited_by: str) -> Invite:
        inv = Invite(id=str(uuid.uuid4()), email=email, invited_by=invited_by)
        self.rows[inv.id] = inv
        return inv

    async def remove(self, invite_id: str) -> None:
        self.rows.pop(invite_id, None)

    async def accept(self, invite_id: str, user_id: str) -> None:
        inv = self.rows[invite_id]
        inv.accepted_at = datetime.now(UTC)
        inv.accepted_by_user_id = user_id

    async def list_all(self) -> list[Invite]:
        return list(self.rows.values())
