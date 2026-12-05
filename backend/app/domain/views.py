"""View models: what each screen shows, as plain JSON-ready data.

The React screens render these today; a Sane page builder can turn the same
data into page-view blocks later. Keys are camelCase because that is the shape
the existing screens already consume.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .catalog import Zone
from .models import (
    AlertSummary,
    FeatureCollection,
    GeoCandidate,
    Invite,
    Landmark,
    MapData,
    Member,
    PathDanger,
    Principal,
    RouteResult,
    ZoneHit,
)


def _iso(dt: datetime | None) -> str | None:
    """ISO 8601 with an offset. SQLite hands back naive datetimes; every stored
    time is UTC, so say so, or browsers would read it as local time."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.isoformat()


def membership_view(p: Principal, group_id: str) -> dict[str, Any]:
    """The signed-in member's place in Bugout's group (who they are is Sane's /auth/me)."""
    return {"userId": p.id, "groupId": group_id, "role": p.role}


def landmark_view(lm: Landmark) -> dict[str, Any]:
    return {
        "id": lm.id,
        "userId": lm.user_id,
        "name": lm.name,
        "kind": lm.kind,
        "lat": lm.lat,
        "lng": lm.lng,
        "notes": lm.notes,
        "shared": lm.shared,
        "createdAt": _iso(lm.created_at),
        "updatedAt": _iso(lm.updated_at),
    }


def statuses_view(hits: dict[str, ZoneHit], home: dict[str, Any]) -> dict[str, Any]:
    return {
        "statuses": {k: {"status": h.status, "zoneName": h.zone_name} for k, h in hits.items()},
        "home": home,
    }


def map_data_view(d: MapData) -> dict[str, Any]:
    return {
        "fetchedAt": d.fetched_at.isoformat(),
        "evacZones": d.evac_zones,
        "firePerimeters": d.fire_perimeters,
        "fireLocations": d.fire_locations,
        "errors": d.errors,
        "notice": d.notice,
        "simulation": d.simulation,
        "replay": d.replay,
    }


def route_danger_view(route: RouteResult, danger: PathDanger) -> dict[str, Any]:
    return {
        "mode": route.mode,
        "distanceMiles": route.distance_miles,
        "durationMin": route.duration_min,
        "crossesFire": danger.crosses_fire,
        "activeEvacZones": danger.active_evac_zones,
        "worst": danger.worst,
        "missingLayers": list(danger.missing_layers),
        "coords": [list(c) for c in route.coords],
    }


def alert_view(a: AlertSummary) -> dict[str, Any]:
    return {
        "id": a.id,
        "event": a.event,
        "headline": a.headline,
        "severity": a.severity,
        "urgency": a.urgency,
        "areaDesc": a.area_desc,
        "expires": a.expires,
        "hasGeometry": a.has_geometry,
    }


def alerts_view(
    geojson: FeatureCollection, alerts: list[AlertSummary], error: str | None
) -> dict[str, Any]:
    body: dict[str, Any] = {"geojson": geojson, "alerts": [alert_view(a) for a in alerts]}
    if error:
        body["error"] = error
    return body


def zones_view(zones: tuple[Zone, ...]) -> list[dict[str, Any]]:
    """The zones of concern, for the screens' zone pickers (hazards most relevant first)."""
    return [
        {
            "id": z.id,
            "label": z.label,
            "region": z.region,
            "lat": z.lat,
            "lng": z.lng,
            "zoom": z.zoom,
            "hazards": list(z.hazards),
        }
        for z in zones
    ]


def geo_view(c: GeoCandidate) -> dict[str, Any]:
    return {"label": c.label, "lat": c.lat, "lng": c.lng}


def admin_view(
    pending: list[Invite],
    members: list[Member],
    owner_email: str | None,
    *,
    signup_open: bool = False,
) -> dict[str, Any]:
    return {
        "ownerEmail": owner_email,
        "signupOpen": signup_open,
        "pendingInvites": [
            {"id": i.id, "email": i.email, "createdAt": _iso(i.created_at)} for i in pending
        ],
        "members": [
            {
                "id": m.id,
                "email": m.email,
                "name": m.name,
                "role": m.role,
                "createdAt": _iso(m.created_at),
            }
            for m in members
        ],
    }
