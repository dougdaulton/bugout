"""Public services over HTTP: NWS alerts, Nominatim, OpenRouteService.

The fire and evacuation layers are read through Sane's maps plugin instead
(``adapters/sane/maps.py``).
"""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from ...domain.catalog import BBOX
from ...domain.models import GeoCandidate, LngLat, RouteResult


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


class OpenRouteServiceRouter:
    """Driving routes from openrouteservice. The key is read on every call."""

    URL = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"

    def __init__(self, client: httpx.AsyncClient, key: ApiKeySource) -> None:
        self.client = client
        self.key = key

    async def driving_route(self, origin: LngLat, dest: LngLat) -> RouteResult | None:
        api_key = await self.key.get()
        if not api_key:
            return None
        try:
            res = await self.client.post(
                self.URL,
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
