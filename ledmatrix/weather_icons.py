"""Large weather icons drawn at LED size (24x21 by default), in color.

A big gradient sun, a crescent moon, outlined clouds with rain, snow, lightning
or fog under them. Kinds match ledmatrix.icons (clear_day, partly_cloudy_night,
rain, ...). Icons are built from simple shapes, so any size works.
"""

from __future__ import annotations

import math
from functools import lru_cache

from .canvas import Canvas, Color
from .logos import Pixels, draw_logo

SUN_CORE: Color = (255, 240, 110)
SUN_EDGE: Color = (255, 140, 20)
RAY: Color = (255, 185, 40)
MOON: Color = (235, 225, 170)
STAR: Color = (200, 200, 255)
CLOUD_LIGHT: Color = (215, 225, 240)
CLOUD_BLUE: Color = (110, 175, 255)
CLOUD_DARK: Color = (130, 135, 150)
RAIN: Color = (70, 150, 255)
SNOW: Color = (240, 245, 255)
BOLT: Color = (255, 220, 40)
FOG: Color = (150, 150, 160)


class _Icon:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.px: list[list[Color | None]] = [[None] * w for _ in range(h)]

    def set(self, x: float, y: float, color: Color) -> None:
        xi, yi = int(x), int(y)
        if 0 <= xi < self.w and 0 <= yi < self.h:
            self.px[yi][xi] = color

    def sun(self, cx: float, cy: float, r: float, rays: bool = True) -> None:
        for y in range(self.h):
            for x in range(self.w):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if d <= r:
                    k = d / r
                    self.px[y][x] = tuple(round(a + (b - a) * k) for a, b in zip(SUN_CORE, SUN_EDGE))  # type: ignore[assignment]
        if rays:
            for i in range(8):
                ang = i * math.pi / 4
                nx, ny = -math.sin(ang) * 0.5, math.cos(ang) * 0.5   # half a pixel sideways
                t = r + 1.5
                while t <= r + 4.0:
                    x, y = cx + t * math.cos(ang), cy + t * math.sin(ang)
                    self.set(x + nx, y + ny, RAY)                     # 2-pixel-wide rays
                    self.set(x - nx, y - ny, RAY)
                    t += 0.5

    def moon(self, cx: float, cy: float, r: float) -> None:
        for y in range(self.h):
            for x in range(self.w):
                px, py = x + 0.5, y + 0.5
                if math.hypot(px - cx, py - cy) <= r and math.hypot(px - cx - r * 0.55, py - cy + r * 0.35) > r * 0.85:
                    self.px[y][x] = MOON

    def cloud(self, x0: float, y0: float, scale: float, outline: Color, fill_k: float = 0.25) -> None:
        """A puffy cloud whose box starts at (x0, y0); 20x12 pixels at scale 1."""
        circles = ((5.5, 7.0, 4.0), (11.0, 5.0, 5.0), (16.0, 7.5, 3.5))
        def inside(px: float, py: float) -> bool:
            u, v = (px - x0) / scale, (py - y0) / scale
            if 5.5 <= u <= 16.0 and 7.0 <= v <= 11.0:
                return True
            return any(math.hypot(u - cx, v - cy) <= r for cx, cy, r in circles) and v <= 11.0
        fill = tuple(round(c * fill_k) for c in outline)
        for y in range(self.h):
            for x in range(self.w):
                if not inside(x + 0.5, y + 0.5):
                    continue
                edge = any(not inside(x + 0.5 + dx, y + 0.5 + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                self.px[y][x] = outline if edge else fill  # type: ignore[assignment]

    def drops(self, color: Color, xs: list[int], top: int, length: int = 3, rows: int = 2) -> None:
        """Slanted streaks, in staggered rows so the rain looks like it's falling."""
        for row in range(rows):
            for i, x in enumerate(xs):
                x0, y0 = x + row * 2.5, top + row * 4 + (i % 2)
                for k in range(length):
                    self.set(x0 - k * 0.5, y0 + k, color)

    def flakes(self, xs: list[int], top: int) -> None:
        for i, x in enumerate(xs):
            y = top + (i % 2) * 3
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                self.set(x + dx, y + dy, SNOW)

    def bolt(self, x: int, y: int) -> None:
        for dx, dy in ((2, 0), (3, 0), (1, 1), (2, 1), (0, 2), (1, 2), (2, 2), (3, 2), (2, 3), (1, 4), (2, 4), (0, 5), (1, 5), (0, 6)):
            self.set(x + dx, y + dy, BOLT)


@lru_cache(maxsize=64)
def icon(kind: str, w: int = 24, h: int = 21) -> Pixels:
    """Pixels for a weather kind, drawn for a w x h box."""
    i = _Icon(w, h)
    s = min(w / 24, h / 21)                     # shapes are laid out for 24x21
    cx, cy = w / 2, h / 2
    if kind == "clear_day":
        i.sun(cx, cy, 6.5 * s)
    elif kind == "clear_night":
        i.moon(cx - 1, cy, 7.5 * s)
        for sx, sy in ((cx + 7 * s, cy - 6 * s), (cx + 9 * s, cy + 2 * s)):
            i.set(sx, sy, STAR)
    elif kind in ("partly_cloudy_day", "partly_cloudy_night"):
        if kind.endswith("day"):
            i.sun(cx + 4 * s, cy - 3.5 * s, 4.2 * s)
        else:
            i.moon(cx + 4 * s, cy - 3.5 * s, 5.5 * s)
        i.cloud(cx - 12 * s, cy - 2 * s, 0.95 * s, CLOUD_LIGHT)
    elif kind == "cloudy":
        i.cloud(cx - 7 * s, cy - 8.5 * s, 0.75 * s, CLOUD_DARK)
        i.cloud(cx - 11 * s, cy - 4 * s, 1.0 * s, CLOUD_LIGHT)
    elif kind == "fog":
        i.cloud(cx - 10 * s, cy - 10 * s, 0.9 * s, CLOUD_DARK)
        for row, (a, b) in enumerate(((2, 20), (5, 23), (1, 18))):
            for x in range(round(a * s), round(b * s)):
                if x % 3 != 2:
                    i.set(x, cy + (3 + row * 3) * s, FOG)
    else:  # precipitation: a cloud with something falling out of it
        dark = kind in ("rain", "thunderstorm")
        i.cloud(cx - 10 * s, cy - 10.5 * s, 1.0 * s, CLOUD_DARK if dark else CLOUD_BLUE)
        top = round(cy + 2.5 * s)
        cols = [round(cx + d * s) for d in (-7, -2, 3, 8)]
        if kind == "snow":
            i.flakes(cols, top + 1)
        elif kind == "drizzle":
            i.drops(RAIN, cols[::2], top, length=2)
        elif kind == "thunderstorm":
            i.drops(RAIN, [cols[0], cols[3]], top, rows=1)
            i.bolt(round(cx - 1 * s), top)
        else:
            i.drops(RAIN, cols, top)
    return i.px


def draw_weather_icon(canvas: Canvas, kind: str, x: int, y: int, w: int = 24, h: int = 21) -> None:
    draw_logo(canvas, icon(kind, w, h), x, y)
