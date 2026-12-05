"""Bugout's layers on Sane's maps plugin: feeds, annotation, staleness, route check.

No test touches the network: live feeds go through an httpx mock transport.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sane_core.config import get_settings
from sane_plugin_maps import (
    ArcGISSource,
    GeoJSONUrlSource,
    InlineSource,
    LayerDefinition,
    LayerKind,
    get_layer,
    get_layer_data,
)
from sane_plugin_maps.cache import default_cache
from sane_plugin_maps.errors import FeedError
from sane_plugin_maps.feeds import FeedFetcher

from app.adapters.sane.maps import (
    EVAC_ZONES,
    FIRE_LOCATIONS,
    FIRE_PERIMETERS,
    MAX_STALE_SECONDS,
    MapsHazardFeed,
    StaleFeedError,
    bugout_layers,
    layers_view,
    register_layers,
)
from app.domain.catalog import EVAC_LEVEL_COLORS, SOURCES
from app.domain.geo import classify_route

from .fakes import LOCATIONS, PERIMETERS, square

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from run import HERE as EVAL_DIR  # noqa: E402

pytestmark = pytest.mark.anyio

# The evac layer as SREC publishes it: raw codes, no Bugout annotation.
RAW_EVAC = {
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
    ],
}


@pytest.fixture(autouse=True)
def _fresh_cache(monkeypatch) -> Iterator[None]:
    default_cache.clear()
    monkeypatch.setattr(default_cache, "fetcher_factory", default_cache.fetcher_factory)
    yield
    default_cache.clear()


def inline_layers(evac: dict, perimeters: dict, locations: dict) -> list[LayerDefinition]:
    """Bugout's layer ids over fixed features."""
    return [
        LayerDefinition(EVAC_ZONES, "Evac", LayerKind.FILL, InlineSource(evac)),
        LayerDefinition(FIRE_PERIMETERS, "Perimeters", LayerKind.FILL, InlineSource(perimeters)),
        LayerDefinition(FIRE_LOCATIONS, "Locations", LayerKind.CIRCLE, InlineSource(locations)),
    ]


def test_live_layers_read_the_official_feeds():
    layers = {layer.id: layer for layer in bugout_layers(refresh_seconds=0)}
    evac = layers[EVAC_ZONES]
    assert isinstance(evac.source, ArcGISSource) and evac.source.url == SOURCES["evac_zones"]
    assert evac.refresh_seconds == 1  # 0 (no cache) becomes the plugin's minimum
    for layer_id, key in ((FIRE_PERIMETERS, "fire_perimeters"), (FIRE_LOCATIONS, "fire_locations")):
        source = layers[layer_id].source
        assert isinstance(source, GeoJSONUrlSource)
        parts = urlsplit(source.url)
        assert source.url.startswith(SOURCES[key] + "/query?")
        query = parse_qs(parts.query)
        assert query["f"] == ["geojson"] and query["spatialRel"] == ["esriSpatialRelIntersects"]
        assert query["geometry"] == ["-117.85,47.35,-116.85,48.15"]
    # Zone colours: Level 1 green, 2 yellow, 3 red, keyed by the annotated level.
    assert evac.style.color_property == "__level"
    assert evac.style.color_map == {str(k): v for k, v in EVAC_LEVEL_COLORS.items()}
    assert [e.value for e in evac.legend] == ["1", "2", "3"]


async def test_live_feeds_go_through_the_plugin(monkeypatch):
    # The fake feed hosts don't resolve here; sane-core's guard still checks the URL shape.
    monkeypatch.setenv("REGISTRY_ALLOW_PRIVATE_URLS", "true")
    get_settings.cache_clear()
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        path = request.url.path
        if "Evacuation_Areas" in path:
            return httpx.Response(200, json=copy.deepcopy(RAW_EVAC))
        if "Perimeters" in path:
            return httpx.Response(200, json=PERIMETERS)
        return httpx.Response(200, json=LOCATIONS)

    default_cache.fetcher_factory = lambda: FeedFetcher(transport=httpx.MockTransport(handler))
    try:
        register_layers(bugout_layers())
        feed = MapsHazardFeed()
        evac = await feed.evac_zones()
        assert [f["properties"]["__level"] for f in evac["features"]] == [3, 1]
        assert evac["features"][1]["properties"]["__name"] == "North Valley"
        # The plugin's copy stays as fetched; the annotated copy is reused until a refetch.
        cached = (await get_layer_data(EVAC_ZONES)).data
        assert "__level" not in cached["features"][0]["properties"]
        assert await feed.evac_zones() is evac
        assert (await feed.fire_perimeters())["features"]
        assert (await feed.fire_locations())["features"]
    finally:
        get_settings.cache_clear()
    evac_query = next(u for u in seen if "Evacuation_Areas" in u.path)
    assert evac_query.params["where"] == "1=1" and evac_query.params["outSR"] == "4326"
    assert all("geometry" in u.params for u in seen if "WFIGS" in u.path)
    assert len(seen) == 3  # one fetch per layer, then the cache answers


async def test_a_feed_that_never_answered_is_unreadable(monkeypatch):
    monkeypatch.setenv("REGISTRY_ALLOW_PRIVATE_URLS", "true")
    get_settings.cache_clear()
    default_cache.fetcher_factory = lambda: FeedFetcher(
        transport=httpx.MockTransport(lambda _r: httpx.Response(503))
    )
    try:
        register_layers(bugout_layers())
        feed = MapsHazardFeed()
        with pytest.raises(FeedError):
            await feed.evac_zones()
        with pytest.raises(FeedError):
            await feed.crosses_fire([(-117.5, 47.6), (-117.4, 47.6)])
    finally:
        get_settings.cache_clear()


async def test_old_data_from_a_failing_feed_is_not_trusted():
    register_layers(inline_layers(RAW_EVAC, PERIMETERS, LOCATIONS))
    feed = MapsHazardFeed()
    assert (await feed.evac_zones())["features"]
    entry = await get_layer_data(EVAC_ZONES)

    # A recent failure: the last good copy is still served.
    entry.error = "The feed answered HTTP 503."
    entry.fetched_at = datetime.now(UTC) - timedelta(seconds=MAX_STALE_SECONDS - 60)
    assert (await feed.evac_zones())["features"]

    # Failing for longer than the cut-off: the layer counts as unreadable.
    entry.fetched_at = datetime.now(UTC) - timedelta(seconds=MAX_STALE_SECONDS + 60)
    with pytest.raises(StaleFeedError):
        await feed.evac_zones()
    with pytest.raises(StaleFeedError):
        await feed.evac_zones_crossed([(-117.5, 47.66), (-117.3, 47.66)])


async def test_route_check_on_the_plugin_scores_every_eval_route():
    cases = json.loads((EVAL_DIR / "cases.json").read_text())
    evac = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": (
                    {"type": "MultiPolygon", "coordinates": z["multi"]}
                    if "multi" in z
                    else {"type": "Polygon", "coordinates": z["poly"]}
                ),
                "properties": {"EvacLevel": z["level"], "IncidentName": z["name"]},
            }
            for z in cases["layers"]["evac"]
        ],
    }
    fire = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": p}, "properties": {}}
            for p in cases["layers"]["fire"]
        ],
    }
    register_layers(inline_layers(evac, fire, {"type": "FeatureCollection", "features": []}))
    feed = MapsHazardFeed()
    failed = []
    for c in cases["routes"]:
        path = [tuple(p) for p in c["path"]]
        d = classify_route(await feed.crosses_fire(path), await feed.evac_zones_crossed(path))
        got = {"fire": d.crosses_fire, "worst": d.worst}
        if got != c["expect"]:
            failed.append(f"{c['id']} {c['what']}: expected {c['expect']!r}, got {got!r}")
    assert not failed, "\n".join(failed)


async def test_a_route_with_both_ends_in_one_spot_is_a_point_check():
    register_layers(inline_layers(RAW_EVAC, PERIMETERS, LOCATIONS))
    feed = MapsHazardFeed()
    inside_l3 = (-117.40, 47.66)
    crossed = await feed.evac_zones_crossed([inside_l3, inside_l3])
    assert [p["__level"] for p in crossed] == [3]
    assert not await feed.crosses_fire([inside_l3, inside_l3])


async def test_layers_view_has_styles_and_legends_but_no_feed_urls():
    fixed = (RAW_EVAC, PERIMETERS, LOCATIONS)
    live = bugout_layers()
    pairs = zip(live, fixed, strict=True)
    register_layers([dataclasses.replace(lyr, source=InlineSource(fc)) for lyr, fc in pairs])
    await get_layer_data(EVAC_ZONES)
    view = layers_view()
    assert view["tiles"]["url"].startswith("https://") and view["tiles"]["attribution"]
    by_id = {layer["id"]: layer for layer in view["layers"]}
    assert list(by_id) == [EVAC_ZONES, FIRE_PERIMETERS, FIRE_LOCATIONS]
    evac = by_id[EVAC_ZONES]
    assert evac["kind"] == "fill" and evac["style"]["colorProperty"] == "__level"
    assert evac["style"]["colorMap"]["3"] == EVAC_LEVEL_COLORS[3]
    assert evac["fetchedAt"] and evac["error"] is None
    assert by_id[FIRE_LOCATIONS]["kind"] == "circle" and by_id[FIRE_LOCATIONS]["fetchedAt"] is None
    assert "http" not in json.dumps(view["layers"])
    assert get_layer(EVAC_ZONES) is not None
