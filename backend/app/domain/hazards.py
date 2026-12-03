"""Live map layers, route danger, alerts and address lookup."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from .catalog import ALERT_SEVERITY_RANK
from .errors import UpstreamError
from .geo import haversine_miles, path_danger
from .landmarks import LandmarkService
from .models import (
    AlertSummary,
    FeatureCollection,
    GeoCandidate,
    MapData,
    PathDanger,
    Principal,
    RouteResult,
    Scope,
    empty_fc,
)
from .ports import AlertFeed, Geocoder, HazardFeed, Router


async def _or_empty(
    name: str, fetch: Callable[[], Awaitable[FeatureCollection]], errors: list[str]
) -> FeatureCollection:
    try:
        return await fetch()
    except Exception as exc:  # noqa: BLE001 - one failed layer must not sink the others
        errors.append(f"{name}: {exc}")
        return empty_fc()


class MapDataService:
    def __init__(self, hazards: HazardFeed) -> None:
        self.hazards = hazards

    async def snapshot(self) -> MapData:
        errors: list[str] = []
        evac, perims, locs = await asyncio.gather(
            _or_empty("evacZones", self.hazards.evac_zones, errors),
            _or_empty("firePerimeters", self.hazards.fire_perimeters, errors),
            _or_empty("fireLocations", self.hazards.fire_locations, errors),
        )
        return MapData(
            fetched_at=datetime.now(UTC),
            evac_zones=evac,
            fire_perimeters=perims,
            fire_locations=locs,
            errors=errors,
            notice=getattr(self.hazards, "notice", None),
            notice_key=getattr(self.hazards, "notice_key", None),
        )


def straight_line(origin: tuple[float, float], dest: tuple[float, float]) -> RouteResult:
    return RouteResult(
        coords=[origin, dest],
        distance_miles=haversine_miles(origin, dest),
        duration_min=None,
        mode="straight-line",
    )


class RouteDangerService:
    """Is the drive between two landmarks safe? Falls back to a straight line."""

    def __init__(self, landmarks: LandmarkService, router: Router, hazards: HazardFeed) -> None:
        self.landmarks = landmarks
        self.router = router
        self.hazards = hazards

    async def check(
        self, scope: Scope, principal: Principal, from_id: str, to_id: str
    ) -> tuple[RouteResult, PathDanger]:
        a, b = await self.landmarks.get_pair(scope, principal, from_id, to_id)
        origin, dest = (a.lng, a.lat), (b.lng, b.lat)
        try:
            route = await self.router.driving_route(origin, dest)
        except Exception:  # noqa: BLE001 - network/key failure still yields a usable line
            route = None
        route = route or straight_line(origin, dest)
        failed: list[str] = []
        perims, evac = await asyncio.gather(
            _or_empty("firePerimeters", self.hazards.fire_perimeters, failed),
            _or_empty("evacZones", self.hazards.evac_zones, failed),
        )
        danger = path_danger(route.coords, perims, evac)
        if not failed:
            return route, danger
        # A layer is missing, so "clear" can't be claimed. A danger we did find stands.
        missing = tuple(msg.split(":", 1)[0] for msg in failed)
        worst = danger.worst if danger.worst in ("l2", "l3") else "unknown"
        return route, replace(danger, worst=worst, missing_layers=missing)


def summarize_alerts(features: list[dict[str, Any]]) -> list[AlertSummary]:
    """NWS features to panel rows, most severe first."""
    out: list[AlertSummary] = []
    for f in features:
        p = f.get("properties") or {}
        out.append(
            AlertSummary(
                id=str(f.get("id") or p.get("id") or uuid.uuid4().hex),
                event=str(p.get("event") or "Alert"),
                headline=str(p.get("headline") or ""),
                severity=str(p.get("severity") or "Unknown"),
                urgency=str(p.get("urgency") or ""),
                area_desc=str(p.get("areaDesc") or ""),
                expires=str(p["expires"]) if p.get("expires") else None,
                has_geometry=bool(f.get("geometry")),
            )
        )
    out.sort(key=lambda a: ALERT_SEVERITY_RANK.get(a.severity, 0), reverse=True)
    return out


class AlertService:
    def __init__(self, feed: AlertFeed) -> None:
        self.feed = feed

    async def for_point(
        self, lat: float, lng: float
    ) -> tuple[FeatureCollection, list[AlertSummary], str | None]:
        """Alerts are best-effort: a feed failure returns empty lists plus the error."""
        try:
            features = await self.feed.active_alerts(lat, lng)
        except Exception as exc:  # noqa: BLE001
            return empty_fc(), [], str(exc)
        return {"type": "FeatureCollection", "features": features}, summarize_alerts(features), None


class GeocodeService:
    MIN_QUERY = 3

    def __init__(self, geocoder: Geocoder) -> None:
        self.geocoder = geocoder

    async def search(self, query: str) -> list[GeoCandidate]:
        q = (query or "").strip()
        if len(q) < self.MIN_QUERY:
            return []
        try:
            return await self.geocoder.search(q)
        except Exception as exc:  # noqa: BLE001
            raise UpstreamError(
                f"Address lookup failed: {exc}",
                key="bugout.error.address_lookup_failed",
                params={"detail": exc},
            ) from exc
