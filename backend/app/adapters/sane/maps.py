"""Bugout's hazard layers on Sane's maps plugin (``sane-plugin-maps``).

Bugout registers three layers with the plugin: evacuation zones, fire
perimeters and fire locations. The plugin fetches each feed (with sane-core's
outbound URL guard, a timeout and a size cap), caches it per layer, and keeps
serving the last good copy when a later fetch fails. It also indexes each
layer's features once per fetch for the route check.

What the plugin doesn't do, Bugout does here (see docs/SANE.md):

- the evac level and name (``__level``, ``__name``): the plugin has no
  per-layer transform, so evac properties are annotated on the way out;
- the Spokane-area box on the fire feeds: ``ArcGISSource`` has no spatial
  filter, so those layers read a prebuilt ArcGIS query URL;
- a cut-off for stale data: a layer whose fetches have failed for longer than
  ``MAX_STALE_SECONDS`` counts as unreadable, so an old copy is never graded as
  current.

Layers live in the plugin's process-wide registry. :func:`register_layers`
replaces Bugout's layers (the last call wins), so the demo can swap in its
made-up fire.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from sane_plugin_maps import (
    ArcGISSource,
    FeatureIndex,
    GeoJSONUrlSource,
    InlineSource,
    LayerDefinition,
    LayerKind,
    LegendEntry,
    StyleHints,
    get_layer,
    get_layer_data,
    point_in_zones,
    register_layer,
    route_check,
    unregister_layer,
)
from sane_plugin_maps.cache import CacheEntry, default_cache
from sane_plugin_maps.config import get_maps_settings

from ...domain.catalog import (
    BBOX,
    EVAC_LEVEL_COLORS,
    EVAC_LEVEL_LABELS,
    EVAC_NO_LEVEL_COLOR,
    FIRE_LOCATION_COLOR,
    FIRE_PERIMETER_COLOR,
    SOURCES,
    BBox,
)
from ...domain.demo import demo_scenario_layers
from ...domain.geo import annotate_evac, annotate_evac_properties
from ...domain.models import FeatureCollection, LngLat

EVAC_ZONES = "evac-zones"
FIRE_PERIMETERS = "fire-perimeters"
FIRE_LOCATIONS = "fire-locations"
LAYER_IDS = (EVAC_ZONES, FIRE_PERIMETERS, FIRE_LOCATIONS)

# The screens flag data older than 15 minutes; past that, a layer whose
# fetches keep failing is treated as unreadable rather than served stale.
MAX_STALE_SECONDS = 15 * 60


class StaleFeedError(RuntimeError):
    """The layer's feed has been failing for too long to trust its last copy."""


def bbox_query_url(layer_url: str, bbox: BBox) -> str:
    """An ArcGIS layer's GeoJSON query, limited to features that touch ``bbox``."""
    params = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
        "geometry": f"{bbox.west},{bbox.south},{bbox.east},{bbox.north}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
    }
    return f"{layer_url.rstrip('/')}/query?{urlencode(params)}"


def bugout_layers(*, scenario: bool = False, refresh_seconds: int = 60) -> list[LayerDefinition]:
    """Bugout's three layers: live feeds, or the demo's made-up fire (``scenario``)."""
    fake = demo_scenario_layers() if scenario else None
    refresh = max(1, refresh_seconds)
    evac_colors = {str(level): color for level, color in EVAC_LEVEL_COLORS.items()}
    return [
        LayerDefinition(
            id=EVAC_ZONES,
            name="Evacuation zones",
            description="Official SREC evacuation areas; published only while an order is active.",
            kind=LayerKind.FILL,
            source=(
                InlineSource(fake["evacZones"]) if fake else ArcGISSource(SOURCES["evac_zones"])
            ),
            # Coloured by the level Bugout reads from each zone (geo.normalize_level).
            style=StyleHints(
                color=EVAC_NO_LEVEL_COLOR,
                opacity=0.22,
                line_width=2.0,
                color_property="__level",
                color_map=evac_colors,
            ),
            legend=[
                LegendEntry(EVAC_LEVEL_LABELS[level], color, str(level))
                for level, color in EVAC_LEVEL_COLORS.items()
            ],
            refresh_seconds=refresh,
        ),
        LayerDefinition(
            id=FIRE_PERIMETERS,
            name="Fire perimeters",
            description="NIFC WFIGS current interagency fire perimeters.",
            kind=LayerKind.FILL,
            source=(
                InlineSource(fake["firePerimeters"])
                if fake
                else GeoJSONUrlSource(bbox_query_url(SOURCES["fire_perimeters"], BBOX))
            ),
            style=StyleHints(color=FIRE_PERIMETER_COLOR, opacity=0.25, line_width=2.0),
            legend=[LegendEntry("Fire perimeter", FIRE_PERIMETER_COLOR)],
            refresh_seconds=refresh,
        ),
        LayerDefinition(
            id=FIRE_LOCATIONS,
            name="Fire locations",
            description="NIFC WFIGS current incident locations.",
            kind=LayerKind.CIRCLE,
            source=(
                InlineSource(fake["fireLocations"])
                if fake
                else GeoJSONUrlSource(bbox_query_url(SOURCES["fire_locations"], BBOX))
            ),
            style=StyleHints(color=FIRE_LOCATION_COLOR, opacity=0.9, circle_radius=6.0),
            legend=[LegendEntry("Fire location", FIRE_LOCATION_COLOR)],
            refresh_seconds=refresh,
        ),
    ]


def register_layers(layers: list[LayerDefinition]) -> None:
    """Put Bugout's layers in the plugin's registry, replacing any earlier ones."""
    for layer in layers:
        unregister_layer(layer.id)
        register_layer(layer)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def layers_view() -> dict[str, Any]:
    """The base map and Bugout's layers as the screens draw them.

    Same content as the plugin's ``/layers`` route (no feed URLs), served from
    Bugout's API because the plugin's routes need a Sane sign-in.
    """
    settings = get_maps_settings()
    layers: list[dict[str, Any]] = []
    for layer_id in LAYER_IDS:
        layer = get_layer(layer_id)
        if layer is None:
            continue
        entry = default_cache.entry(layer_id)
        layers.append(
            {
                "id": layer.id,
                "name": layer.name,
                "description": layer.description,
                "kind": layer.kind.value,
                "style": {
                    "color": layer.style.color,
                    "opacity": layer.style.opacity,
                    "lineWidth": layer.style.line_width,
                    "circleRadius": layer.style.circle_radius,
                    "colorProperty": layer.style.color_property,
                    "colorMap": dict(layer.style.color_map),
                },
                "legend": [
                    {"label": e.label, "color": e.color, "value": e.value} for e in layer.legend
                ],
                "fetchedAt": _iso(entry.fetched_at) if entry else None,
                "error": entry.error if entry else None,
            }
        )
    return {
        "tiles": {"url": settings.tile_url, "attribution": settings.tile_attribution},
        "layers": layers,
    }


class MapsHazardFeed:
    """``HazardFeed`` and ``RouteCheck`` on the maps plugin's cached layers.

    ``notice`` labels layers that aren't live data (the demo's made-up fire);
    ``notice_key`` is its string in app/locales, for the screens' other languages.
    """

    def __init__(self, *, notice: str | None = None, notice_key: str | None = None) -> None:
        self.notice = notice
        self.notice_key = notice_key
        # The fetched evac layer and its annotated copy.
        self._evac: tuple[FeatureCollection, FeatureCollection] | None = None

    async def _entry(self, layer_id: str) -> CacheEntry:
        entry = await get_layer_data(layer_id)  # raises FeedError with no data at all
        if entry.error and entry.fetched_at:
            age = (datetime.now(UTC) - entry.fetched_at).total_seconds()
            if age > MAX_STALE_SECONDS:
                raise StaleFeedError(f"no good fetch for {int(age // 60)} min ({entry.error})")
        return entry

    async def _index(self, layer_id: str) -> FeatureIndex:
        entry = await self._entry(layer_id)
        # The plugin's per-fetch slot for parsed geometries, as its own routes use it.
        if entry.index is None:
            entry.index = FeatureIndex(entry.data or {})
        return entry.index

    async def evac_zones(self) -> FeatureCollection:
        entry = await self._entry(EVAC_ZONES)
        data = entry.data or {"type": "FeatureCollection", "features": []}
        if self._evac is None or self._evac[0] is not data:
            # Annotate a copy: the cached feed stays as fetched.
            self._evac = (data, annotate_evac(copy.deepcopy(data)))
        return self._evac[1]

    async def fire_perimeters(self) -> FeatureCollection:
        return (await self._entry(FIRE_PERIMETERS)).data or {
            "type": "FeatureCollection",
            "features": [],
        }

    async def fire_locations(self) -> FeatureCollection:
        return (await self._entry(FIRE_LOCATIONS)).data or {
            "type": "FeatureCollection",
            "features": [],
        }

    async def _crossed(self, layer_id: str, coords: list[LngLat]) -> list[dict[str, Any]]:
        index = await self._index(layer_id)
        points = [(float(c[0]), float(c[1])) for c in coords]
        if len(set(points)) < 2:
            # Both ends in one spot: the plugin's route check needs a line.
            lng, lat = points[0]
            return [m.properties for m in point_in_zones(index, lng, lat)]
        return [hit.properties for hit in route_check(index, points) if hit.crosses]

    async def crosses_fire(self, coords: list[LngLat]) -> bool:
        return bool(await self._crossed(FIRE_PERIMETERS, coords))

    async def evac_zones_crossed(self, coords: list[LngLat]) -> list[dict[str, Any]]:
        return [
            annotate_evac_properties(dict(props))
            for props in await self._crossed(EVAC_ZONES, coords)
        ]
