"""Ports: what the domain asks the outside world for.

Each is a ``Protocol``; ``adapters/standalone`` and ``adapters/sql`` implement
them today, and a Sane adapter set implements them at migration time.
"""

from __future__ import annotations

from typing import Any, Protocol

from .models import (
    FeatureCollection,
    GeoCandidate,
    Invite,
    Landmark,
    LandmarkDraft,
    LngLat,
    Member,
    Principal,
    Role,
    RouteResult,
    Scope,
)


class LandmarkRepository(Protocol):
    """Every read goes through the adapter's one scoped-read function."""

    async def list_visible(self, scope: Scope) -> list[Landmark]:
        """The caller's own landmarks plus every shared one, within the scope."""
        ...

    async def get(self, scope: Scope, landmark_id: str) -> Landmark | None: ...

    async def add(self, scope: Scope, draft: LandmarkDraft) -> Landmark: ...

    async def update(self, scope: Scope, landmark_id: str, changes: dict[str, Any]) -> Landmark: ...

    async def delete(self, scope: Scope, landmark_id: str) -> None: ...


class MemberRepository(Protocol):
    async def get(self, user_id: str) -> Principal | None: ...

    async def find_by_email(self, email: str) -> Principal | None: ...

    async def create(
        self, *, email: str, name: str | None, image: str | None, role: Role
    ) -> Principal: ...

    async def list_members(self) -> list[Member]: ...


class InviteRepository(Protocol):
    async def find_pending(self, email: str) -> Invite | None: ...

    async def exists(self, email: str) -> bool: ...

    async def add(self, *, email: str, invited_by: str) -> Invite: ...

    async def remove(self, invite_id: str) -> None: ...

    async def accept(self, invite_id: str, user_id: str) -> None: ...

    async def list_all(self) -> list[Invite]: ...


class HazardFeed(Protocol):
    """Live map layers (the maps plugin's cached feeds under Sane).

    Evac zones come annotated (``__level``, ``__name``; see ``geo.annotate_evac``).
    A method raises when its layer can't be read.
    """

    async def evac_zones(self) -> FeatureCollection: ...

    async def fire_perimeters(self) -> FeatureCollection: ...

    async def fire_locations(self) -> FeatureCollection: ...


class RouteCheck(Protocol):
    """Which hazard features a path crosses. Each method raises when its layer
    can't be read, so the caller never mistakes an outage for a clear path."""

    async def crosses_fire(self, coords: list[LngLat]) -> bool:
        """Does the path touch or pass through any fire perimeter?"""
        ...

    async def evac_zones_crossed(self, coords: list[LngLat]) -> list[dict[str, Any]]:
        """Annotated properties (``__level``, ``__name``) of each evac zone the path crosses."""
        ...


class AlertFeed(Protocol):
    async def active_alerts(self, lat: float, lng: float) -> list[dict[str, Any]]:
        """Raw GeoJSON features of active alerts at a point."""
        ...


class Geocoder(Protocol):
    async def search(self, query: str) -> list[GeoCandidate]: ...


class Router(Protocol):
    async def driving_route(self, origin: LngLat, dest: LngLat) -> RouteResult | None:
        """A driving route, or None when routing is unavailable (no key, outage)."""
        ...


class Mailer(Protocol):
    async def send(self, *, to: str, subject: str, html: str) -> None: ...
