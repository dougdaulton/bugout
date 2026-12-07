"""Nominatim's usage policy: one request a second at most, results cached."""

from __future__ import annotations

import httpx
import pytest

from app.adapters.standalone.feeds import NominatimGeocoder

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _geocoder(clock: Clock, *, status: int = 200, **kwargs) -> tuple[NominatimGeocoder, list[str]]:
    asked: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params["q"])
        body = [{"display_name": request.url.params["q"], "lat": "47.6", "lon": "-117.4"}]
        return httpx.Response(status, json=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    geo = NominatimGeocoder(client, "bugout-test", clock=clock, sleep=clock.sleep, **kwargs)
    return geo, asked


async def test_the_same_query_is_answered_from_the_cache():
    clock = Clock()
    geo, asked = _geocoder(clock)
    first = await geo.search("123 Main St, Spokane")
    again = await geo.search("  123 main st,   SPOKANE ")
    assert asked == ["123 Main St, Spokane"]
    assert again == first


async def test_calls_are_spaced_one_second_apart():
    clock = Clock()
    geo, asked = _geocoder(clock)
    await geo.search("a")
    clock.now += 0.25
    await geo.search("b")
    assert asked == ["a", "b"]
    assert clock.slept == [pytest.approx(0.75)]


async def test_no_wait_once_a_second_has_passed():
    clock = Clock()
    geo, _ = _geocoder(clock)
    await geo.search("a")
    clock.now += 5
    await geo.search("b")
    assert clock.slept == []


async def test_cached_answers_expire():
    clock = Clock()
    geo, asked = _geocoder(clock, cache_ttl=60)
    await geo.search("a")
    clock.now += 61
    await geo.search("a")
    assert asked == ["a", "a"]


async def test_failures_are_not_cached():
    clock = Clock()
    geo, asked = _geocoder(clock, status=503)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            await geo.search("a")
    assert asked == ["a", "a"]
