"""The short server-side cache in front of the NWS alerts (no database needed)."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.adapters.standalone.feeds import CachedAlertFeed

pytestmark = pytest.mark.anyio


class CountingFeed:
    def __init__(self, *, fail: bool = False, delay: float = 0.0) -> None:
        self.calls: list[tuple[float, float]] = []
        self.fail = fail
        self.delay = delay

    async def active_alerts(self, lat: float, lng: float) -> list[dict[str, Any]]:
        self.calls.append((lat, lng))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("NWS HTTP 503")
        return [{"id": f"{lat},{lng}"}]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_nearby_points_share_one_call_until_it_expires():
    feed, clock = CountingFeed(), Clock()
    cache = CachedAlertFeed(feed, 60, clock=clock)
    a = await cache.active_alerts(47.65881, -117.42601)
    b = await cache.active_alerts(47.65879, -117.42598)  # same ~100 m cell
    assert a == b == [{"id": "47.659,-117.426"}]
    assert feed.calls == [(47.659, -117.426)]
    await cache.active_alerts(47.70, -117.20)  # another place: its own call
    assert len(feed.calls) == 2
    clock.now += 61
    await cache.active_alerts(47.65881, -117.42601)
    assert len(feed.calls) == 3


async def test_a_failure_is_kept_briefly_then_retried():
    feed, clock = CountingFeed(fail=True), Clock()
    cache = CachedAlertFeed(feed, 60, error_ttl_seconds=10, clock=clock)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            await cache.active_alerts(47.6, -117.4)
    assert len(feed.calls) == 1
    clock.now += 11
    feed.fail = False
    assert await cache.active_alerts(47.6, -117.4) == [{"id": "47.6,-117.4"}]
    assert len(feed.calls) == 2


async def test_concurrent_misses_make_one_call():
    feed = CountingFeed(delay=0.05)
    cache = CachedAlertFeed(feed, 60)
    results = await asyncio.gather(*(cache.active_alerts(47.6, -117.4) for _ in range(10)))
    assert all(r == results[0] for r in results)
    assert len(feed.calls) == 1


async def test_it_keeps_a_bounded_number_of_points():
    feed = CountingFeed()
    cache = CachedAlertFeed(feed, 60, max_entries=2)
    for lat in (47.1, 47.2, 47.3):
        await cache.active_alerts(lat, -117.4)
    await cache.active_alerts(47.1, -117.4)  # the oldest was dropped
    assert len(feed.calls) == 4
    assert len(cache._entries) == 2


async def test_zero_ttl_turns_it_off():
    feed = CountingFeed()
    cache = CachedAlertFeed(feed, 0)
    await cache.active_alerts(47.6, -117.4)
    await cache.active_alerts(47.6, -117.4)
    assert len(feed.calls) == 2
