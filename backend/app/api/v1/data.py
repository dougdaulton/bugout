"""Landmarks, zones, live map layers, alerts, address lookup and the route-danger check.

Who may call what:

- **Anyone, signed in or not:** ``/zones``, ``/map-layers``, ``/map-data`` and
  ``/alerts``. They read public data only (the zones of concern, the layer
  styles, the fire and evacuation feeds, NWS alerts) and nothing about a
  group or a person, so a visitor can browse the map without an account. The
  two that reach outside services are served from caches (the maps plugin's
  per-layer cache; ``CachedAlertFeed`` by point) and limited per visitor
  (``RATE_LIMIT_MAP_DATA``, ``RATE_LIMIT_ALERTS``).
- **Members only:** the landmarks, ``/geocode`` and ``/route-danger`` (the
  last two call paid or rate-limited third-party services on a member's
  behalf). Signed out: 401 ``not_authenticated``.

On a demo site, ``?view=simulated`` swaps the fire and evac layers for the
made-up fire in ``/map-data``, ``/landmarks/status`` and ``/route-danger``,
placed around the caller's own home (or a fixed public place), and
``?view=replay&step=N`` for one step of the real August 2026 Old Trails Fire
(``domain/replay.py``). Elsewhere both are ignored.
"""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sane_core.i18n import translate
from sane_core.security.ratelimit import client_ip, hit_rate_limit

from ...adapters.sane import maps
from ...domain import views
from ...domain.catalog import ZONES
from ...domain.errors import ValidationFailed
from ..deps import (
    Alerts,
    ContainerDep,
    CurrentUser,
    Geocode,
    Landmarks,
    MapData,
    RouteDanger,
    TenantScope,
)

router = APIRouter(tags=["bugout"])


def _per_visitor(scope: str, setting: str) -> Callable[..., Awaitable[None]]:
    """A rate limit by client IP, read from Bugout's settings on each request (429 over it)."""

    async def limit(request: Request, c: ContainerDep) -> None:
        hit_rate_limit(scope, client_ip(request), getattr(c.settings, setting))

    return limit


MapDataLimit = Annotated[None, Depends(_per_visitor("bugout.map_data", "rate_limit_map_data"))]
AlertsLimit = Annotated[None, Depends(_per_visitor("bugout.alerts", "rate_limit_alerts"))]


async def _json(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError:
        return None


@router.get("/landmarks")
async def list_landmarks(scope: TenantScope, landmarks: Landmarks) -> list[dict[str, Any]]:
    return [views.landmark_view(lm) for lm in await landmarks.list(scope)]


@router.post("/landmarks", status_code=201)
async def create_landmark(
    request: Request, scope: TenantScope, user: CurrentUser, landmarks: Landmarks
) -> dict[str, Any]:
    return views.landmark_view(await landmarks.create(scope, user, await _json(request)))


@router.get("/landmarks/status")
async def landmark_statuses(scope: TenantScope, landmarks: Landmarks) -> dict[str, Any]:
    """Zone status per visible landmark, plus the home banner (was computed in the browser)."""
    hits, home = await landmarks.statuses(scope)
    return views.statuses_view(hits, home)


@router.patch("/landmarks/{landmark_id}")
async def update_landmark(
    landmark_id: str,
    request: Request,
    scope: TenantScope,
    user: CurrentUser,
    landmarks: Landmarks,
) -> dict[str, Any]:
    lm = await landmarks.update(scope, user, landmark_id, await _json(request))
    return views.landmark_view(lm)


@router.delete("/landmarks/{landmark_id}", status_code=204)
async def delete_landmark(
    landmark_id: str, scope: TenantScope, user: CurrentUser, landmarks: Landmarks
) -> Response:
    await landmarks.delete(scope, user, landmark_id)
    return Response(status_code=204)


@router.get("/zones")
async def zones() -> list[dict[str, Any]]:
    """The zones of concern: the one list, which the zone pickers read. Public."""
    return views.zones_view(ZONES)


@router.get("/map-layers")
async def map_layers(c: ContainerDep) -> dict[str, Any]:
    """Base map tiles and the fire and evac layers' styles and legends, from the maps plugin.

    Public: fixed per deployment, no outside call. ``simulate`` says whether
    the screens offer the demo's Simulate button.
    """
    return {**maps.layers_view(), "simulate": c.simulates}


@router.get("/map-data")
async def map_data(_: MapDataLimit, service: MapData) -> dict[str, Any]:
    """The fire and evac layers. Public: the same for everyone, from the plugin's cache.

    On a demo site, ``?view=simulated`` serves the made-up fire instead, placed
    around the signed-in caller's own home, or the fixed public place;
    ``?view=replay&step=N`` serves one step of the Old Trails replay.
    """
    snapshot = await service.snapshot()
    body = views.map_data_view(snapshot)
    if snapshot.notice_key:
        # The demo's notice is shown as is, so it comes in the request's language.
        body["notice"] = translate(snapshot.notice_key, default=snapshot.notice)
    return body


@router.get("/alerts")
async def alerts(
    _: AlertsLimit,
    service: Alerts,
    lat: str | None = Query(default=None),
    lng: str | None = Query(default=None),
) -> dict[str, Any]:
    """NWS alerts at a point. Public: the point is the map's centre, not a person's place."""
    try:
        la, ln = float(lat or ""), float(lng or "")
    except ValueError:
        raise ValidationFailed("lat/lng required", key="bugout.error.location_required") from None
    if not (math.isfinite(la) and math.isfinite(ln) and -90 <= la <= 90 and -180 <= ln <= 180):
        raise ValidationFailed("lat/lng out of range", key="bugout.error.location_required")
    geojson, summaries, error = await service.for_point(la, ln)
    return views.alerts_view(geojson, summaries, error)


@router.get("/geocode")
async def geocode(_: CurrentUser, service: Geocode, q: str = "") -> list[dict[str, Any]]:
    return [views.geo_view(c) for c in await service.search(q)]


class RouteDangerBody(BaseModel):
    fromId: str = Field(min_length=1)  # noqa: N815 - matches the screens' JSON
    toId: str = Field(min_length=1)  # noqa: N815


@router.post("/route-danger")
async def route_danger(
    body: RouteDangerBody, scope: TenantScope, user: CurrentUser, service: RouteDanger
) -> dict[str, Any]:
    route, danger = await service.check(scope, user, body.fromId, body.toId)
    return views.route_danger_view(route, danger)
