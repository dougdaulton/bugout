"""Elevation from the free AWS Terrain Tiles (Terrarium PNGs), for the demo's simulated fire.

The tiles are open data on AWS (bucket ``elevation-tiles-prod``), no account or
key. Each pixel stores a height as ``R * 256 + G + B / 256 - 32768`` metres.
Attribution: see docs/DEMO.md ("Terrain data").
"""

from __future__ import annotations

import asyncio
import io
import math
from collections import OrderedDict

import httpx
import numpy as np
from PIL import Image

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
# Zoom 12: a pixel is about 25 m at Spokane's latitude, fine for a 200 m grid.
ZOOM = 12
TILE_PX = 256
# The most tiles one request may need (a 20 km box is about 3 x 3 at zoom 12).
MAX_TILES = 16


def _tile_xy(lng: np.ndarray, lat: np.ndarray, z: int) -> tuple[np.ndarray, np.ndarray]:
    """Fractional Web Mercator tile coordinates (x, y) at zoom ``z``."""
    n = 2**z
    lat = np.clip(lat, -85.0511, 85.0511)
    x = (lng + 180.0) / 360.0 * n
    rad = np.radians(lat)
    y = (1.0 - np.log(np.tan(rad) + 1.0 / np.cos(rad)) / math.pi) / 2.0 * n
    return x, y


def decode_terrarium(png: bytes) -> np.ndarray:
    """A Terrarium tile's heights in metres, shape (256, 256)."""
    rgb = np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), dtype=np.float64)
    return rgb[..., 0] * 256.0 + rgb[..., 1] + rgb[..., 2] / 256.0 - 32768.0


class TerrainTiles:
    """``ElevationSource`` on the AWS Terrain Tiles, with a small in-memory tile cache."""

    def __init__(
        self, client: httpx.AsyncClient, user_agent: str, *, cache_tiles: int = 64
    ) -> None:
        self.client = client
        self.user_agent = user_agent
        self.cache_tiles = cache_tiles
        self._tiles: OrderedDict[tuple[int, int], np.ndarray] = OrderedDict()

    async def _tile(self, x: int, y: int) -> np.ndarray:
        key = (x, y)
        if key in self._tiles:
            self._tiles.move_to_end(key)
            return self._tiles[key]
        url = TILE_URL.format(z=ZOOM, x=x, y=y)
        res = await self.client.get(url, headers={"User-Agent": self.user_agent})
        if res.status_code >= 400:
            raise RuntimeError(f"terrain tile HTTP {res.status_code}")
        heights = await asyncio.to_thread(decode_terrarium, res.content)
        self._tiles[key] = heights
        while len(self._tiles) > self.cache_tiles:
            self._tiles.popitem(last=False)
        return heights

    async def heights(self, lng: np.ndarray, lat: np.ndarray) -> np.ndarray:
        """Heights in metres at each point (nearest pixel). Raises when a tile can't be read."""
        tx, ty = _tile_xy(np.asarray(lng, float), np.asarray(lat, float), ZOOM)
        n = 2**ZOOM
        col = np.floor(tx).astype(int) % n
        row = np.clip(np.floor(ty).astype(int), 0, n - 1)
        keys = sorted(set(zip(col.ravel().tolist(), row.ravel().tolist(), strict=True)))
        if len(keys) > MAX_TILES:
            raise ValueError(f"area needs {len(keys)} terrain tiles (max {MAX_TILES})")
        got = await asyncio.gather(*(self._tile(x, y) for x, y in keys))
        tiles = dict(zip(keys, got, strict=True))
        px = np.clip(((tx - np.floor(tx)) * TILE_PX).astype(int), 0, TILE_PX - 1)
        py = np.clip(((ty - np.floor(ty)) * TILE_PX).astype(int), 0, TILE_PX - 1)
        out = np.empty(np.shape(tx), dtype=float)
        for (x, y), tile in tiles.items():
            here = (col == x) & (row == y)
            out[here] = tile[py[here], px[here]]
        return out
