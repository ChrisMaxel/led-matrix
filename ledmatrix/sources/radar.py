"""Weather radar: RainViewer's free precipitation tiles (the last couple of hours, every
10 minutes) over a dark map from CARTO (map data from OpenStreetMap). No keys.

Free radar tiles go up to zoom level 7 (about 1 km per tile pixel), so "close" is about
200 miles across on a 5-panel display. The map is downloaded once and kept in
assets/cache/radar/.
"""

from __future__ import annotations

import io
import json
import math
import urllib.request
from dataclasses import dataclass

from PIL import Image

from ..logos import ASSET_DIR

MAPS = "https://api.rainviewer.com/public/weather-maps.json"
BASE = "https://basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}.png"
RADAR = "{host}{path}/256/{z}/{x}/{y}/2/1_1.png"
HEADERS = {"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"}
CACHE = ASSET_DIR / "cache" / "radar"
TILE = 256


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def world_pixel(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    """Where a place is on the Web Mercator map at this zoom, in pixels from the top-left."""
    n = TILE * 2 ** zoom
    lat = max(-85.0, min(85.0, lat))
    x = (lon + 180) / 360 * n
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    return x, y


@dataclass
class Area:
    """The patch of map shown: centered on a place, w x h tile pixels at a zoom."""
    lat: float
    lon: float
    zoom: int
    w: int
    h: int

    @property
    def origin(self) -> tuple[int, int]:
        cx, cy = world_pixel(self.lat, self.lon, self.zoom)
        return round(cx - self.w / 2), round(cy - self.h / 2)

    def stitch(self, tile_url) -> Image.Image:
        """The area cut out of the tiles that cover it (tile_url(z, x, y) -> URL)."""
        x0, y0 = self.origin
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        count = 2 ** self.zoom
        for ty in range(y0 // TILE, (y0 + self.h - 1) // TILE + 1):
            if not 0 <= ty < count:
                continue
            for tx in range(x0 // TILE, (x0 + self.w - 1) // TILE + 1):
                tile = Image.open(io.BytesIO(_get(tile_url(self.zoom, tx % count, ty)))).convert("RGBA")
                out.paste(tile, (tx * TILE - x0, ty * TILE - y0))
        return out


def base_map(area: Area) -> Image.Image:
    """The dark map for the area (downloaded once, then read from the cache)."""
    name = f"base_{area.zoom}_{area.lat:.3f}_{area.lon:.3f}_{area.w}x{area.h}.png"
    path = CACHE / name
    if path.exists():
        return Image.open(path).convert("RGBA")
    img = area.stitch(lambda z, x, y: BASE.format(z=z, x=x, y=y))
    CACHE.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return img


def frame_list() -> tuple[str, list[tuple[int, str]]]:
    """(tile host, [(unix time, path)]) for the past radar pictures, oldest first."""
    data = json.loads(_get(MAPS))
    radar = data.get("radar") or {}
    frames = [(int(f["time"]), f["path"]) for f in radar.get("past", [])]
    frames += [(int(f["time"]), f["path"]) for f in radar.get("nowcast", [])]
    return data.get("host", "https://tilecache.rainviewer.com"), frames


def radar_layer(area: Area, host: str, path: str) -> Image.Image:
    return area.stitch(lambda z, x, y: RADAR.format(host=host, path=path, z=z, x=x, y=y))
