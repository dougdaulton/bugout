"""Public services over HTTP: NWS alerts, Nominatim, OpenRouteService.

The fire and evacuation layers are read through Sane's maps plugin instead
(``adapters/sane/maps.py``).
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from ...domain.catalog import BBOX
from ...domain.models import GeoCandidate, LngLat, RouteResult
from ...domain.ports import AlertFeed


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


@dataclass
class _CachedAlerts:
    expires_at: float
    features: list[dict[str, Any]] | None = None
    error: Exception | None = None


class CachedAlertFeed:
    """A short server-side cache in front of an alert feed.

    Anyone may read alerts without signing in, and the map asks for them
    wherever it is centred, so many visitors at the same spot share one
    upstream call per ``ttl_seconds``. Points are rounded to ``precision``
    decimal places (3 is about 100 m) and the feed is asked about the rounded
    point. A failure is kept for ``error_ttl_seconds`` so an outage isn't
    retried on every request. Concurrent misses for one point make one call.
    At most ``max_entries`` points are kept (least recently used go first).
    ``ttl_seconds`` 0 turns the cache off.
    """

    def __init__(
        self,
        feed: AlertFeed,
        ttl_seconds: float,
        *,
        error_ttl_seconds: float = 10.0,
        precision: int = 3,
        max_entries: int = 512,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.feed = feed
        self.ttl = ttl_seconds
        self.error_ttl = min(error_ttl_seconds, ttl_seconds)
        self.precision = precision
        self.max_entries = max_entries
        self.clock = clock
        self._entries: OrderedDict[tuple[float, float], _CachedAlerts] = OrderedDict()
        self._locks: dict[tuple[float, float], asyncio.Lock] = {}

    def _fresh(self, key: tuple[float, float]) -> _CachedAlerts | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.expires_at <= self.clock():
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return entry

    def _store(self, key: tuple[float, float], entry: _CachedAlerts) -> None:
        self._entries[key] = entry
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    @staticmethod
    def _answer(entry: _CachedAlerts) -> list[dict[str, Any]]:
        if entry.error is not None:
            raise entry.error
        return list(entry.features or [])

    async def active_alerts(self, lat: float, lng: float) -> list[dict[str, Any]]:
        if self.ttl <= 0:
            return await self.feed.active_alerts(lat, lng)
        key = (round(lat, self.precision), round(lng, self.precision))
        if (entry := self._fresh(key)) is not None:
            return self._answer(entry)
        lock = self._locks.setdefault(key, asyncio.Lock())
        try:
            async with lock:
                # Another request may have filled it while this one waited.
                if (entry := self._fresh(key)) is not None:
                    return self._answer(entry)
                try:
                    features = await self.feed.active_alerts(*key)
                except Exception as exc:
                    self._store(key, _CachedAlerts(self.clock() + self.error_ttl, error=exc))
                    raise
                self._store(key, _CachedAlerts(self.clock() + self.ttl, features=features))
                return list(features)
        finally:
            if not lock.locked():
                self._locks.pop(key, None)


class NominatimGeocoder:
    """OpenStreetMap Nominatim, biased (not bounded) to the area of interest.

    Nominatim's usage policy (operations.osmfoundation.org/policies/nominatim)
    allows at most one request a second and asks that results be cached. So
    calls from this process are spaced ``min_interval`` seconds apart (others
    wait their turn), and answers are kept for ``cache_ttl`` seconds per
    query, at most ``max_entries`` queries (least recently used go first).
    Failures aren't cached.
    """

    URL = "https://nominatim.openstreetmap.org/search"

    def __init__(
        self,
        client: httpx.AsyncClient,
        user_agent: str,
        *,
        min_interval: float = 1.0,
        cache_ttl: float = 24 * 3600.0,
        max_entries: int = 256,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self.client = client
        self.user_agent = user_agent
        self.min_interval = min_interval
        self.cache_ttl = cache_ttl
        self.max_entries = max_entries
        self.clock = clock
        self.sleep = sleep
        self._cache: OrderedDict[str, tuple[float, list[GeoCandidate]]] = OrderedDict()
        self._gate = asyncio.Lock()
        self._last_call: float | None = None

    @staticmethod
    def _key(query: str) -> str:
        return " ".join(query.split()).casefold()

    def _cached(self, key: str) -> list[GeoCandidate] | None:
        hit = self._cache.get(key)
        if hit is None:
            return None
        expires_at, results = hit
        if expires_at <= self.clock():
            del self._cache[key]
            return None
        self._cache.move_to_end(key)
        return list(results)

    async def search(self, query: str) -> list[GeoCandidate]:
        key = self._key(query)
        if (hit := self._cached(key)) is not None:
            return hit
        async with self._gate:
            # Another request may have asked the same thing while this one waited.
            if (hit := self._cached(key)) is not None:
                return hit
            if self._last_call is not None:
                wait = self._last_call + self.min_interval - self.clock()
                if wait > 0:
                    await self.sleep(wait)
            try:
                results = await self._fetch(query)
            finally:
                self._last_call = self.clock()
            if self.cache_ttl > 0:
                self._cache[key] = (self.clock() + self.cache_ttl, results)
                self._cache.move_to_end(key)
                while len(self._cache) > self.max_entries:
                    self._cache.popitem(last=False)
        return list(results)

    async def _fetch(self, query: str) -> list[GeoCandidate]:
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


class ApiKeySource(Protocol):
    """Where a feed gets its key at call time (the app's Connection, see adapters/sql)."""

    async def get(self) -> str | None: ...

    async def report(self, ok: bool) -> None:
        """A call with the key went through (``True``) or the service refused the key."""
        ...


class StaticKey:
    """A fixed key (or none): for tests and one-off scripts."""

    def __init__(self, api_key: str | None) -> None:
        self.api_key = api_key

    async def get(self) -> str | None:
        return self.api_key

    async def report(self, ok: bool) -> None:
        return None


#: openrouteservice's API, as HeiGIT serves it since api.openrouteservice.org
#: was shut down (Nov 2026). Existing keys work here unchanged. Set
#: OPENROUTESERVICE_URL to use another host, such as a self-hosted instance.
OPENROUTESERVICE_URL = "https://api.heigit.org/openrouteservice"
DIRECTIONS_PATH = "/v2/directions/driving-car/geojson"


class OpenRouteServiceRouter:
    """Driving routes from openrouteservice. The key is read on every call."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        key: ApiKeySource,
        base_url: str = OPENROUTESERVICE_URL,
    ) -> None:
        self.client = client
        self.key = key
        self.url = base_url.rstrip("/") + DIRECTIONS_PATH

    async def driving_route(self, origin: LngLat, dest: LngLat) -> RouteResult | None:
        api_key = await self.key.get()
        if not api_key:
            return None
        try:
            res = await self.client.post(
                self.url,
                headers={"Authorization": api_key},
                json={"coordinates": [list(origin), list(dest)]},
            )
            if res.status_code in (401, 403):
                await self.key.report(False)  # the key itself was refused
                return None
            res.raise_for_status()
            feat = (res.json().get("features") or [{}])[0]
            coords = (feat.get("geometry") or {}).get("coordinates") or [origin, dest]
            summary = (feat.get("properties") or {}).get("summary") or {}
            dist, dur = summary.get("distance"), summary.get("duration")
            result = RouteResult(
                coords=[(float(c[0]), float(c[1])) for c in coords],
                distance_miles=dist / 1609.344 if dist is not None else None,
                duration_min=dur / 60 if dur is not None else None,
                mode="driving",
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
            return None  # the domain falls back to a straight line
        await self.key.report(True)
        return result
