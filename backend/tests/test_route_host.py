"""Where the driving-route check sends its calls (no database needed).

openrouteservice's old host, api.openrouteservice.org, was shut down in Nov
2026; HeiGIT serves the same API under api.heigit.org/openrouteservice.
"""

from __future__ import annotations

import httpx
import pytest

from app.adapters.standalone.feeds import OpenRouteServiceRouter, StaticKey
from app.config import Settings

pytestmark = pytest.mark.anyio

ORIGIN, DEST = (-117.40, 47.66), (-117.20, 47.70)


def _ors(seen: list[str]) -> httpx.MockTransport:
    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [list(ORIGIN), list(DEST)]},
                        "properties": {"summary": {"distance": 1609.344, "duration": 60}},
                    }
                ]
            },
        )

    return httpx.MockTransport(answer)


async def test_routes_go_to_heigit_by_default():
    seen: list[str] = []
    async with httpx.AsyncClient(transport=_ors(seen)) as http:
        route = await OpenRouteServiceRouter(http, StaticKey("k")).driving_route(ORIGIN, DEST)
    assert route is not None
    assert seen == ["https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson"]


async def test_the_base_address_is_one_setting(monkeypatch):
    monkeypatch.setenv("OPENROUTESERVICE_URL", "https://ors.example.org/ors/")
    base = Settings(_env_file=None).openrouteservice_url  # type: ignore[call-arg]
    seen: list[str] = []
    async with httpx.AsyncClient(transport=_ors(seen)) as http:
        await OpenRouteServiceRouter(http, StaticKey("k"), base).driving_route(ORIGIN, DEST)
    assert seen == ["https://ors.example.org/ors/v2/directions/driving-car/geojson"]


def test_the_default_setting_is_heigit(monkeypatch):
    monkeypatch.delenv("OPENROUTESERVICE_URL", raising=False)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.openrouteservice_url == "https://api.heigit.org/openrouteservice"


def test_a_blank_setting_means_the_default(monkeypatch):
    monkeypatch.setenv("OPENROUTESERVICE_URL", "")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.openrouteservice_url == "https://api.heigit.org/openrouteservice"
