"""The AWS Terrain Tiles adapter: decoding Terrarium PNGs and reading heights at points."""

from __future__ import annotations

import io

import httpx
import numpy as np
import pytest
from PIL import Image

from app.adapters.standalone.terrain import MAX_TILES, TerrainTiles, decode_terrarium

pytestmark = pytest.mark.anyio


def _png(height_m: float) -> bytes:
    v = height_m + 32768.0
    r, g = divmod(int(v), 256)
    b = int(round((v - int(v)) * 256))
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), (r, g, b)).save(buf, format="PNG")
    return buf.getvalue()


def test_decode_terrarium_reads_metres():
    assert decode_terrarium(_png(612.5))[0, 0] == pytest.approx(612.5)
    assert decode_terrarium(_png(-20.0))[10, 10] == pytest.approx(-20.0)


async def test_heights_fetch_each_tile_once():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, content=_png(700.0))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        tiles = TerrainTiles(http, "test")
        lng = np.array([[-117.49, -117.48], [-117.49, -117.48]])
        lat = np.array([[47.74, 47.74], [47.73, 47.73]])
        out = await tiles.heights(lng, lat)
        await tiles.heights(lng, lat)
    assert out.shape == (2, 2) and np.allclose(out, 700.0)
    assert seen and all(p.startswith("/elevation-tiles-prod/terrarium/12/") for p in seen)
    assert len(seen) == len(set(seen))


async def test_a_failed_tile_raises():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(503))
    ) as http:
        with pytest.raises(RuntimeError):
            await TerrainTiles(http, "test").heights(np.array([-117.0]), np.array([47.0]))


async def test_too_wide_an_area_raises_before_fetching():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: pytest.fail("fetched"))
    ) as http:
        lng = np.linspace(-118.0, -116.0, MAX_TILES * 4)
        with pytest.raises(ValueError):
            await TerrainTiles(http, "test").heights(lng, np.full_like(lng, 47.0))
