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
    Membership,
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
    """Memberships in Bugout's group (Sane's ``memberships``)."""

    async def membership(self, user_id: str) -> Membership | None:
        """The account's membership in the group, in any status, or None."""
        ...

    async def add(self, user_id: str, role: Role, *, invited_by: str | None = None) -> None:
        """Make the account an approved member with ``role`` (reusing an old row)."""
        ...

    async def find_by_email(self, email: str) -> Member | None:
        """The approved member with this email, if any."""
        ...

    async def list_members(self) -> list[Member]:
        """Approved members, oldest first."""
        ...


class InviteRepository(Protocol):
    """Open invites to Bugout's group (Sane's ``invites``)."""

    async def claim(self, email: str, user_id: str) -> Invite | None:
        """Mark the open invite to ``email`` accepted by ``user_id``; None if there is none."""
        ...

    async def exists(self, email: str) -> bool:
        """Whether an open invite to ``email`` exists."""
        ...

    async def add(self, *, email: str, invited_by: str) -> Invite: ...

    async def remove(self, invite_id: str) -> None: ...

    async def list_open(self) -> list[Invite]:
        """Invites not yet accepted, revoked or expired, oldest first."""
        ...


class HazardFeed(Protocol):
    """Live map layers (the maps plugin's cached feeds under Sane).

    Evac zones come annotated (``__level``, ``__name``; see ``geo.annotate_evac``).
    A method raises when its layer can't be read.
    """

    async def evac_zones(self) -> FeatureCollection: ...

    async def fire_perimeters(self) -> FeatureCollection: ...

    async def fire_locations(self) -> FeatureCollection: ...


class ElevationSource(Protocol):
    """Ground heights, for the demo's simulated fire (which runs faster uphill)."""

    async def heights(self, lng: Any, lat: Any) -> Any:
        """Heights in metres at each point of two same-shape arrays of lng and lat.

        Raises when they can't be read; the fire then burns on flat ground.
        """
        ...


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
