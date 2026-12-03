"""Zone classification and route danger.

Ported from the TypeScript ``lib/firetracker/zones.ts`` + ``routing.ts``.
Geometry uses Shapely (GEOS) in place of Turf: ``covers`` matches Turf's
``booleanPointInPolygon`` (boundary counts as inside) and ``intersects`` matches
``booleanIntersects``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from typing import Any

from shapely.errors import GEOSException
from shapely.geometry import LineString, Point, shape
from shapely.geometry.base import BaseGeometry

from .catalog import EVAC_LEVEL_FIELDS, EVAC_NAME_FIELDS
from .models import (
    STATUS_RANK,
    FeatureCollection,
    LngLat,
    PathDanger,
    ZoneHit,
    ZoneStatus,
)

Level = int | None  # 1, 2, 3 or None

_POLYGONAL = {"Polygon", "MultiPolygon"}

_LEVEL_TEXT = re.compile(r"\blevel\s*([123])\b")
_LEVEL_WORDS: dict[str, Level] = {
    "ready": 1,
    "get ready": 1,
    "be ready": 1,
    "set": 2,
    "get set": 2,
    "be set": 2,
    "go": 3,
    "go now": 3,
}


def _features(fc: FeatureCollection | None) -> list[dict[str, Any]]:
    feats = (fc or {}).get("features")
    return feats if isinstance(feats, list) else []


def _geometry(feature: dict[str, Any]) -> BaseGeometry | None:
    geom = feature.get("geometry")
    if not geom:
        return None
    try:
        return shape(geom)
    except (GEOSException, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return None


def pick_field(props: dict[str, Any], fields: Iterable[str]) -> Any:
    for key in fields:
        value = props.get(key)
        if value is not None and value != "":
            return value
    return None


def normalize_level(value: Any) -> Level:
    """Normalise the SREC ``EvacLevel`` into 1, 2, 3 or None.

    The official layer uses coded values: "01"/"02"/"03" are Levels 1-3, while
    "100" (All Clear), "800" (Pre Plan, not active), "04"/"05" (hazmat) and
    "999" are not active fire-evacuation levels.
    """
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in ("01", "1"):
        return 1
    if s in ("02", "2"):
        return 2
    if s in ("03", "3"):
        return 3
    # Text fallback. Match "Level N" or a bare Ready / Set / Go label, never a
    # word inside other text: "ongoing", "reset" and "may go home" are not orders.
    m = _LEVEL_TEXT.search(s)
    if m:
        return int(m.group(1))  # type: ignore[return-value]
    return _LEVEL_WORDS.get(" ".join(re.findall(r"[a-z]+", s)))


def annotate_evac_properties(props: dict[str, Any]) -> dict[str, Any]:
    """Add ``__level`` (1/2/3/None) and ``__name`` to one evac zone's properties."""
    props["__level"] = normalize_level(pick_field(props, EVAC_LEVEL_FIELDS))
    props["__name"] = pick_field(props, EVAC_NAME_FIELDS) or "Evacuation area"
    return props


def annotate_evac(fc: FeatureCollection) -> FeatureCollection:
    """Add ``__level`` (1/2/3/None) and ``__name`` to each evac feature's properties."""
    for f in _features(fc):
        f["properties"] = annotate_evac_properties(f.get("properties") or {})
    return fc


def level_to_status(level: Level, in_zone: bool) -> ZoneStatus:
    if not in_zone:
        return "none"
    return {3: "l3", 2: "l2", 1: "l1"}.get(level or 0, "none")  # type: ignore[return-value]


def status_for_point(lng: float, lat: float, evac: FeatureCollection) -> ZoneHit:
    """Which evac zone is this point in? The most severe level wins."""
    pt = Point(lng, lat)
    best: Level = None
    in_any = False
    zone_name: str | None = None
    for f in _features(evac):
        geom = f.get("geometry") or {}
        if geom.get("type") not in _POLYGONAL:
            continue
        poly = _geometry(f)
        if poly is None:
            continue
        try:
            inside = poly.covers(pt)
        except GEOSException:
            continue
        if inside:
            in_any = True
            props = f.get("properties") or {}
            lvl = props.get("__level")
            zone_name = props.get("__name") or zone_name
            if lvl and (best is None or lvl > best):
                best = lvl
    return ZoneHit(status=level_to_status(best, in_any), zone_name=zone_name)


def worst_status(hits: Iterable[ZoneHit]) -> ZoneHit:
    """Worst of several hits (ties go to the later one, as the old UI did)."""
    worst: ZoneStatus = "none"
    zone: str | None = None
    for hit in hits:
        if STATUS_RANK[hit.status] >= STATUS_RANK[worst]:
            worst = hit.status
            zone = hit.zone_name or zone
    return ZoneHit(status=worst, zone_name=zone)


def crossed_features(coords: list[LngLat], fc: FeatureCollection) -> list[dict[str, Any]]:
    """Properties of every feature in ``fc`` that the path touches or passes through."""
    if len(coords) < 2:
        return []
    line = LineString(coords)
    out: list[dict[str, Any]] = []
    for f in _features(fc):
        geom = _geometry(f)
        if geom is None:
            continue
        try:
            if line.intersects(geom):
                out.append(f.get("properties") or {})
        except GEOSException:
            continue
    return out


def classify_route(crosses_fire: bool, evac_crossed: Iterable[dict[str, Any]]) -> PathDanger:
    """The verdict for a path, given whether it crosses a fire perimeter and the
    (annotated) properties of the evac zones it crosses. Only Level 2/3 count."""
    active: list[str] = []
    worst_level: Level = None
    for props in evac_crossed:
        lvl = props.get("__level")
        if not lvl or lvl < 2:
            continue  # only Set/Go zones count on a route
        active.append(props.get("__name") or "zone")
        if worst_level is None or lvl > worst_level:
            worst_level = lvl

    if crosses_fire or worst_level == 3:
        worst: ZoneStatus = "l3"
    elif worst_level == 2:
        worst = "l2"
    else:
        worst = "none"
    return PathDanger(crosses_fire=crosses_fire, active_evac_zones=active, worst=worst)


def path_danger(
    coords: list[LngLat], perimeters: FeatureCollection, evac: FeatureCollection
) -> PathDanger:
    """Does a path cross a fire perimeter or an active (Level 2/3) evac zone?"""
    if len(coords) < 2:
        return PathDanger(crosses_fire=False, active_evac_zones=[], worst="none")
    return classify_route(
        bool(crossed_features(coords, perimeters)), crossed_features(coords, evac)
    )


def haversine_miles(a: LngLat, b: LngLat) -> float:
    r = 3958.8
    d_lat = math.radians(b[1] - a[1])
    d_lng = math.radians(b[0] - a[0])
    s = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(a[1])) * math.cos(math.radians(b[1])) * math.sin(d_lng / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(s))
