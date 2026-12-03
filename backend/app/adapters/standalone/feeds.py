"""Public services over HTTP: NWS alerts, Nominatim, OpenRouteService, Resend.

The fire and evacuation layers are read through Sane's maps plugin instead
(``adapters/sane/maps.py``).
"""

from __future__ import annotations

from typing import Any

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
