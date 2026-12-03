"""Landmarks, zones, live map layers, alerts, address lookup and the route-danger check."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field
from sane_core.i18n import translate

from ...adapters.sane import maps
from ...domain import views
from ...domain.catalog import ZONES
from ...domain.errors import ValidationFailed
from ..deps import Alerts, CurrentUser, Geocode, Landmarks, MapData, RouteDanger, TenantScope

router = APIRouter(tags=["bugout"])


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
async def zones(_: CurrentUser) -> list[dict[str, Any]]:
    """The zones of concern: the one list, which the zone pickers read."""
    return views.zones_view(ZONES)


@router.get("/map-layers")
async def map_layers(_: CurrentUser) -> dict[str, Any]:
    """Base map tiles and the fire and evac layers' styles and legends, from the maps plugin."""
    return maps.layers_view()


@router.get("/map-data")
async def map_data(_: CurrentUser, service: MapData) -> dict[str, Any]:
    snapshot = await service.snapshot()
    body = views.map_data_view(snapshot)
    if snapshot.notice_key:
        # The demo's notice is shown as is, so it comes in the request's language.
        body["notice"] = translate(snapshot.notice_key, default=snapshot.notice)
    return body


@router.get("/alerts")
async def alerts(
    _: CurrentUser,
    service: Alerts,
    lat: str | None = Query(default=None),
    lng: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        la, ln = float(lat or ""), float(lng or "")
    except ValueError:
        raise ValidationFailed("lat/lng required", key="bugout.error.location_required") from None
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
