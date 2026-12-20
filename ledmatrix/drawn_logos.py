"""Logos and icons drawn as pixel art at LED size (30x30), so they stay crisp.

Each function returns Pixels (rows of colors, None = off) for draw_logo().
To use your own image instead, most screens accept a PNG from assets/icons/.
"""

from __future__ import annotations

import math
from datetime import date
from functools import lru_cache

from .canvas import Color
from .logos import Pixels

SIZE = 30


def _blank() -> list[list[Color | None]]:
    return [[None] * SIZE for _ in range(SIZE)]


def _disc(x: int, y: int, cx: float, cy: float, r: float) -> bool:
    return (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r


def _rounded_square(x: int, y: int, inset: float = 1, radius: float = 6) -> bool:
    lo, hi = inset, SIZE - inset
    cx, cy = x + 0.5, y + 0.5
    if not (lo <= cx <= hi and lo <= cy <= hi):
        return False
    dx = max(lo + radius - cx, 0, cx - (hi - radius))
    dy = max(lo + radius - cy, 0, cy - (hi - radius))
    return dx * dx + dy * dy <= radius * radius


@lru_cache(maxsize=None)
def spotify() -> Pixels:
    """Green disc with three black arcs (the arcs are just unlit LEDs)."""
    green: Color = (30, 215, 96)
    px = _blank()
    arcs = ((36.0, 26.0, 2.6, 9.5), (36.0, 21.0, 2.3, 7.5), (36.0, 16.0, 2.0, 5.5))  # cy, r, thickness, half-width
    for y in range(SIZE):
        for x in range(SIZE):
            if not _disc(x, y, 15, 15, 14.5):
                continue
            px[y][x] = green
            for cy, r, th, half in arcs:
                d = math.hypot(x + 0.5 - 15, y + 0.5 - cy)
                if r - th <= d <= r and abs(x + 0.5 - 15) <= half:
                    px[y][x] = None
    return px


@lru_cache(maxsize=None)
def steam() -> Pixels:
    """Steam-blue disc with the white piston: a big ring joined to a small one."""
    blue: Color = (32, 92, 160)
    white: Color = (235, 235, 235)
    px = _blank()
    big, small = (19.5, 11.0), (9.0, 20.5)
    for y in range(SIZE):
        for x in range(SIZE):
            if not _disc(x, y, 15, 15, 14.5):
                continue
            px[y][x] = blue
            dx, dy = x + 0.5, y + 0.5
            d_big = math.hypot(dx - big[0], dy - big[1])
            d_small = math.hypot(dx - small[0], dy - small[1])
            # Rod from the small ring toward the big one.
            t = max(0.0, min(1.0, ((dx - small[0]) * (big[0] - small[0]) + (dy - small[1]) * (big[1] - small[1]))
                             / ((big[0] - small[0]) ** 2 + (big[1] - small[1]) ** 2)))
            rod = math.hypot(dx - (small[0] + t * (big[0] - small[0])), dy - (small[1] + t * (big[1] - small[1])))
            if 3.0 <= d_big <= 5.6 or d_big <= 1.6 or d_small <= 3.4 or (rod <= 1.6 and d_big > 5.6):
                px[y][x] = white
    return px


@lru_cache(maxsize=None)
def bible() -> Pixels:
    """A brown leather Bible: gold cross on the cover, cream page edges, red ribbon."""
    cover: Color = (150, 78, 30)
    spine: Color = (100, 48, 16)
    edge: Color = (120, 60, 22)        # the cover's raised border
    pages: Color = (240, 225, 180)
    gold: Color = (255, 200, 60)
    ribbon: Color = (210, 30, 40)
    px = _blank()

    def rect(x0, y0, w, h, color):
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    px[y][x] = color

    rect(9, 4, 17, 23, pages)          # page block, peeking out right and bottom
    rect(6, 2, 18, 23, cover)          # front cover
    rect(6, 2, 3, 23, spine)           # spine side
    for x in range(9, 24):             # raised border along the top and bottom of the cover
        px[2][x] = px[24][x] = edge
    px[2][6] = px[24][6] = None        # rounded corners
    px[2][23] = px[24][23] = None
    rect(15, 6, 2, 14, gold)           # cross: upright
    rect(11, 10, 10, 2, gold)          #        crossbar
    rect(19, 25, 2, 4, ribbon)         # bookmark ribbon hanging out the bottom
    px[28][19] = None
    return px


def calendar(day: date) -> Pixels:
    """A tear-off calendar page showing the month and today's date."""
    from .canvas import Canvas
    from .fonts import FONT_3X5, FONT_TEXT

    red: Color = (215, 45, 45)
    page: Color = (200, 200, 200)
    ring: Color = (120, 120, 120)
    c = Canvas(SIZE, SIZE)
    for y in range(SIZE):
        for x in range(SIZE):
            if _rounded_square(x, y, inset=2, radius=3):
                c.pixels[y][x] = red if y < 11 else page
    for rx in (9, 20):                                    # binder rings
        c.fill_rect(rx, 1, 2, 4, ring)
    month = f"{day:%b}".upper()
    c.draw_text(month, (SIZE - FONT_3X5.text_width(month)) // 2, 5, (255, 255, 255), FONT_3X5)
    num = str(day.day)
    num_y = FONT_TEXT.top_for(12, 16)
    # Black on the light page = unlit LEDs, which reads as dark numbers.
    c.draw_text(num, (SIZE - FONT_TEXT.text_width(num)) // 2, num_y, (0, 0, 0), FONT_TEXT)
    return [[None if px == (0, 0, 0) else px for px in row] for row in c.pixels]


def printer(filament: Color | None = None) -> Pixels:
    """A gantry 3D printer (like a Bambu Lab A1): frame, toolhead, bed and the part,
    drawn in the loaded filament's color."""
    frame: Color = (150, 150, 160)
    head: Color = (235, 235, 235)
    accent: Color = (0, 174, 66)           # Bambu green
    bed: Color = (90, 90, 100)
    part: Color = filament or (0, 200, 255)
    px = _blank()

    def rect(x0, y0, w, h, color):
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    px[y][x] = color

    rect(3, 2, 2, 26, frame)        # left post
    rect(25, 2, 2, 26, frame)       # right post
    rect(3, 2, 24, 2, frame)        # top bar
    rect(5, 10, 20, 2, frame)       # X gantry
    rect(12, 7, 6, 8, head)         # toolhead
    rect(12, 7, 6, 1, accent)
    rect(14, 15, 2, 2, accent)      # nozzle
    rect(1, 27, 28, 2, frame)       # base
    rect(6, 24, 18, 2, bed)         # bed
    rect(11, 18, 8, 6, part)        # the print
    return px


@lru_cache(maxsize=None)
def warning(size: int = 24) -> Pixels:
    """A yellow warning triangle with a dark "!" (unlit LEDs), size x size."""
    yellow: Color = (255, 210, 0)
    px: list[list[Color | None]] = [[None] * size for _ in range(size)]
    top, bottom = 1, size - 2
    for y in range(top, bottom + 1):
        half = (y - top + 1) * (size / 2 - 1) / (bottom - top + 1)
        for x in range(size):
            if abs(x + 0.5 - size / 2) <= half:
                px[y][x] = yellow
    cx = size // 2 - 1
    for y in range(round(size * 0.35), round(size * 0.68)):    # the "!" stroke
        px[y][cx] = px[y][cx + 1] = None
    for y in range(round(size * 0.75), round(size * 0.75) + 2):  # and its dot
        px[y][cx] = px[y][cx + 1] = None
    return px


@lru_cache(maxsize=None)
def status(ok: bool) -> Pixels:
    """A green disc with a check mark, or a red one with an X."""
    color: Color = (40, 190, 80) if ok else (220, 50, 50)
    px = _blank()
    for y in range(SIZE):
        for x in range(SIZE):
            if _disc(x, y, 15, 15, 14):
                px[y][x] = color
    mark = ([(8 + i, 15 + i) for i in range(5)] + [(12 + i, 19 - i) for i in range(11)]) if ok else \
           ([(9 + i, 9 + i) for i in range(12)] + [(9 + i, 20 - i) for i in range(12)])
    for x, y in mark:
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):     # 2-pixel-thick strokes
            if 0 <= x + dx < SIZE and 0 <= y + dy < SIZE:
                px[y + dy][x + dx] = (255, 255, 255)
    return px
