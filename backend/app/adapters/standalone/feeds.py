"""Public data feeds: ArcGIS (evac + fire), NWS alerts, Nominatim, OpenRouteService, Resend."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from ...domain.catalog import BBOX, SOURCES
from ...domain.geo import annotate_evac
from ...domain.models import FeatureCollection, GeoCandidate, LngLat, RouteResult


class _TTLCache:
    """One value per key, held for ``ttl`` seconds; concurrent callers share one fetch."""

    def __init__(self, ttl: float) -> None:
        self.ttl = ttl
        self._data: dict[str, tuple[float, Any]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, key: str, fetch: Callable[[], Awaitable[Any]]) -> Any:
        if self.ttl <= 0:
            return await fetch()
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            hit = self._data.get(key)
            if hit and time.monotonic() - hit[0] < self.ttl:
                return hit[1]
            value = await fetch()
            self._data[key] = (time.monotonic(), value)
            return value


class ArcGisHazardFeed:
    """Live layers from ArcGIS feature services, as GeoJSON."""

    def __init__(self, client: httpx.AsyncClient, cache_seconds: float = 60) -> None:
        self.client = client
        self.cache = _TTLCache(cache_seconds)

    async def query(self, url: str, use_bbox: bool) -> FeatureCollection:
        params = {
            "where": "1=1",
            "outFields": "*",
            "outSR": "4326",
            "f": "geojson",
            "returnGeometry": "true",
        }
        if use_bbox:
            params.update(
                geometry=f"{BBOX.west},{BBOX.south},{BBOX.east},{BBOX.north}",
                geometryType="esriGeometryEnvelope",
                inSR="4326",
                spatialRel="esriSpatialRelIntersects",
            )
        res = await self.client.get(url.rstrip("/") + "/query", params=params)
        if res.status_code >= 400:
            raise RuntimeError(f"ArcGIS HTTP {res.status_code}")
        body = res.json()
        if isinstance(body, dict) and body.get("error"):
            raise RuntimeError("ArcGIS error")
        feats = body.get("features") if isinstance(body, dict) else None
        return {"type": "FeatureCollection", "features": feats if isinstance(feats, list) else []}

    async def evac_zones(self) -> FeatureCollection:
        return await self.cache.get("evac", lambda: self._evac())

    async def _evac(self) -> FeatureCollection:
        return annotate_evac(await self.query(SOURCES["evac_zones"], use_bbox=False))

    async def fire_perimeters(self) -> FeatureCollection:
        return await self.cache.get(
            "perims", lambda: self.query(SOURCES["fire_perimeters"], use_bbox=True)
        )

    async def fire_locations(self) -> FeatureCollection:
        return await self.cache.get(
            "locs", lambda: self.query(SOURCES["fire_locations"], use_bbox=True)
        )


class NwsAlertFeed:
    """NOAA / NWS active alerts at a point. Key-less; NWS asks for a descriptive User-Agent."""

    BASE = "https://api.weather.gov"

    def __init__(self, client: httpx.AsyncClient, user_agent: str) -> None:
        self.client = client
        self.user_agent = user_agent

    async def active_alerts(self, lat: float, lng: float) -> list[dict[str, Any]]:
        res = await self.client.get(
            f"{self.BASE}/alerts/active",
            params={"status": "actual", "message_type": "alert,update", "point": f"{lat},{lng}"},
            headers={"User-Agent": self.user_agent, "Accept": "application/geo+json"},
        )
        if res.status_code >= 400:
            raise RuntimeError(f"NWS HTTP {res.status_code}")
        feats = res.json().get("features")
        return feats if isinstance(feats, list) else []


class NominatimGeocoder:
    """OpenStreetMap Nominatim, biased (not bounded) to the area of interest."""

    URL = "https://nominatim.openstreetmap.org/search"

    def __init__(self, client: httpx.AsyncClient, user_agent: str) -> None:
        self.client = client
        self.user_agent = user_agent

    async def search(self, query: str) -> list[GeoCandidate]:
        res = await self.client.get(
            self.URL,
            params={
                "format": "jsonv2",
                "limit": "6",
                "countrycodes": "us",
                "addressdetails": "0",
                "bounded": "0",
                # left,top,right,bottom
                "viewbox": f"{BBOX.west},{BBOX.north},{BBOX.east},{BBOX.south}",
                "q": query,
            },
            headers={"User-Agent": self.user_agent},
        )
        if res.status_code >= 400:
            raise RuntimeError(f"Nominatim HTTP {res.status_code}")
        out: list[GeoCandidate] = []
        for r in res.json():
            try:
                out.append(
                    GeoCandidate(label=r["display_name"], lat=float(r["lat"]), lng=float(r["lon"]))
                )
            except (KeyError, TypeError, ValueError):
                continue
        return out


class OpenRouteServiceRouter:
    URL = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"

    def __init__(self, client: httpx.AsyncClient, api_key: str | None) -> None:
        self.client = client
        self.api_key = api_key

    async def driving_route(self, origin: LngLat, dest: LngLat) -> RouteResult | None:
        if not self.api_key:
            return None
        try:
            res = await self.client.post(
                self.URL,
                headers={"Authorization": self.api_key},
                json={"coordinates": [list(origin), list(dest)]},
            )
            res.raise_for_status()
            feat = (res.json().get("features") or [{}])[0]
            coords = (feat.get("geometry") or {}).get("coordinates") or [origin, dest]
            summary = (feat.get("properties") or {}).get("summary") or {}
            dist, dur = summary.get("distance"), summary.get("duration")
            return RouteResult(
                coords=[(float(c[0]), float(c[1])) for c in coords],
                distance_miles=dist / 1609.344 if dist is not None else None,
                duration_min=dur / 60 if dur is not None else None,
                mode="driving",
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
            return None  # the domain falls back to a straight line


class ResendMailer:
    URL = "https://api.resend.com/emails"

    def __init__(self, client: httpx.AsyncClient, api_key: str, sender: str) -> None:
        self.client = client
        self.api_key = api_key
        self.sender = sender

    async def send(self, *, to: str, subject: str, html: str) -> None:
        res = await self.client.post(
            self.URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"from": self.sender, "to": [to], "subject": subject, "html": html},
        )
        if res.status_code >= 400:
            raise RuntimeError(f"Resend HTTP {res.status_code}")


class LogMailer:
    """Dev fallback when no mail key is set: prints the link instead of sending it."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    async def send(self, *, to: str, subject: str, html: str) -> None:
        self.sent.append({"to": to, "subject": subject, "html": html})
        print(f"[mail:dev] to={to} subject={subject!r}\n{html}")
