"""World map with day and night: the sunlit half in color, the night half dark with
city lights, and a soft twilight band between them that moves through the day.

Uses NASA's Blue Marble and Earth at Night images (assets/maps/). Needs Pillow.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from ...canvas import Canvas, Color
from ...logos import ASSET_DIR
from ..base import Screen

LAT_TOP, LAT_BOTTOM = 80.0, -70.0      # the images are cropped to these latitudes
TWILIGHT = (-8.0, 2.0)                 # sun altitude (deg): fully night below, fully day above
NIGHT_DIM = 0.22                       # night side = the day map this bright, plus city lights
HOME: Color = (255, 60, 60)
SUN: Color = (255, 230, 80)


def subsolar_point(t: datetime) -> tuple[float, float]:
    """(lat, lon) where the sun is straight overhead at time t (NOAA approximation)."""
    t = t.astimezone(timezone.utc)
    hours = t.hour + t.minute / 60 + t.second / 3600
    g = 2 * math.pi / 365 * (t.timetuple().tm_yday - 1 + (hours - 12) / 24)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eq_time = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                        - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))   # minutes
    lon = -15.0 * (hours - 12 + eq_time / 60)
    return math.degrees(decl), (lon + 180) % 360 - 180


def _led_day(c: tuple[int, int, int]) -> Color:
    """Lift the dark ocean and land so they show on LEDs."""
    return tuple(min(255, round(255 * (v / 255) ** 0.72 * 1.1)) for v in c)  # type: ignore[return-value]


def _led_night(c: tuple[int, int, int]) -> Color:
    """Keep city lights bright, push the dim night land toward black."""
    return tuple(min(255, round(255 * (v / 255) ** 1.4 * 1.3)) for v in c)  # type: ignore[return-value]


class WorldMapScreen(Screen):
    refresh_interval = 60.0     # the day/night line moves about a pixel every few minutes

    def __init__(self, width: int = 128, marker: tuple[float, float] | None = None, show_sun: bool = True):
        """width: map width in pixels (the panel is 32 tall).
        marker: (lat, lon) to mark, e.g. home. show_sun: dot where the sun is overhead."""
        self.width = width
        self.marker = marker
        self.show_sun = show_sun
        self._day: list[list[Color]] | None = None
        self._night: list[list[Color]] | None = None
        self.pixels: list[list[Color]] | None = None
        self.sun: tuple[float, float] | None = None

    def _load(self, height: int) -> None:
        from PIL import Image  # optional dependency, only needed for this screen

        def load(name: str, fix) -> list[list[Color]]:
            img = Image.open(ASSET_DIR / "maps" / name).convert("RGB").resize((self.width, height), Image.LANCZOS)
            return [[fix(img.getpixel((x, y))) for x in range(self.width)] for y in range(height)]

        self._day = load("earth_day.png", _led_day)
        lights = load("earth_night.png", _led_night)
        # Night: a dim copy of the day map so the continents still show, with the
        # city lights on top.
        self._night = [[tuple(max(round(d * NIGHT_DIM), l) for d, l in zip(dp, lp))  # type: ignore[misc]
                        for dp, lp in zip(drow, lrow)] for drow, lrow in zip(self._day, lights)]

    def update_data(self, height: int = 32) -> None:
        if self._day is None:
            self._load(height)
        sun_lat, sun_lon = self.sun = subsolar_point(datetime.now(timezone.utc))
        sd, cd = math.sin(math.radians(sun_lat)), math.cos(math.radians(sun_lat))
        lo, hi = TWILIGHT
        out = []
        for y in range(height):
            lat = math.radians(LAT_TOP - (y + 0.5) / height * (LAT_TOP - LAT_BOTTOM))
            sl, cl = math.sin(lat), math.cos(lat)
            row = []
            for x in range(self.width):
                lon = -180 + (x + 0.5) / self.width * 360
                alt = math.degrees(math.asin(max(-1.0, min(1.0, sl * sd + cl * cd * math.cos(math.radians(lon - sun_lon))))))
                k = min(1.0, max(0.0, (alt - lo) / (hi - lo)))      # 0 = night, 1 = day
                k = k * k * (3 - 2 * k)                             # smooth the twilight edge
                d, n = self._day[y][x], self._night[y][x]  # type: ignore[index]
                row.append(tuple(round(nv + (dv - nv) * k) for dv, nv in zip(d, n)))
            out.append(row)
        self.pixels = out  # type: ignore[assignment]

    def _xy(self, lat: float, lon: float, height: int) -> tuple[int, int]:
        x = int((lon + 180) / 360 * self.width) % self.width
        y = int((LAT_TOP - lat) / (LAT_TOP - LAT_BOTTOM) * height)
        return x, y

    def draw(self, canvas: Canvas) -> int:
        if self.pixels is None:
            return self.draw_status(canvas, "WORLD MAP")
        for y, row in enumerate(self.pixels[:canvas.height]):
            canvas.pixels[y][:self.width] = row
        if self.show_sun and self.sun:
            x, y = self._xy(*self.sun, canvas.height)
            canvas.fill_rect(x - 1, y - 1, 2, 2, SUN)
        if self.marker:
            x, y = self._xy(*self.marker, canvas.height)
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                canvas.set_pixel(x + dx, y + dy, HOME)
        return self.width
