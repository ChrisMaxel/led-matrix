"""Small helpers for pixel-art animations: sprites from text, colors, and the base class.

Animations draw with Pillow, which works in C, so a full 320x32 picture takes a few
milliseconds even on a Raspberry Pi 3. Sprites are written as rows of characters, each
character a color from a palette ('.' = see-through):

    FISH = sprite([
        "..oo.",
        ".oooo",
    ], {"o": (255, 140, 0)})
"""

from __future__ import annotations

import colorsys
import math
import random

from PIL import Image, ImageDraw

from ...canvas import Color
from ...fonts import FONT_3X5, FONT_5X7, BitmapFont

BLACK: Color = (0, 0, 0)


class Animation:
    """One pixel-art animation. Make a new one for each showing."""

    title = ""                      # shown on the web page
    seconds: float | None = None    # how long it wants to play (None = the screen's setting)

    def __init__(self, width: int, height: int, rng: random.Random, options: dict):
        self.w, self.h, self.rng, self.options = width, height, rng, options
        self.t = 0.0
        # The part that's on the panel while the ticker stops (a scene drawn wider than the
        # panel fades in and out on either side): put the moon, the sun, the palms in here.
        self.core = options.get("core", (0, width))

    def core_x(self, frac: float) -> float:
        """A spot across the panel's part: 0 = its left edge, 1 = its right edge."""
        return self.core[0] + frac * (self.core[1] - self.core[0])

    def step(self, dt: float) -> None:
        """Move everything along by dt seconds."""
        self.t += dt

    def image(self) -> Image.Image:
        """The current picture: an RGB image, width x height."""
        raise NotImplementedError

    def backdrop(self) -> Image.Image | None:
        """Its unchanging background (water, sky), if it has one: the strips before and
        after it fade this in and out, so it blends into the ticker."""
        return None


def sprite(rows: list[str], palette: dict[str, Color]) -> Image.Image:
    """Pixel art from rows of characters ('.' or ' ' = see-through) -> an RGBA image."""
    w = max(len(r) for r in rows)
    img = Image.new("RGBA", (w, len(rows)), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in palette:
                px[x, y] = (*palette[ch], 255)
    return img


def flip(img: Image.Image) -> Image.Image:
    return img.transpose(Image.FLIP_LEFT_RIGHT)


def paste(dest: Image.Image, spr: Image.Image, x: float, y: float) -> None:
    """Draw a sprite with its top-left at (x, y), clipped at the edges."""
    dest.paste(spr, (round(x), round(y)), spr)


def recolor(img: Image.Image, mapping: dict[Color, Color]) -> Image.Image:
    """The same sprite with some colors swapped (a fish in another color)."""
    out = img.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a and (r, g, b) in mapping:
                px[x, y] = (*mapping[(r, g, b)], a)
    return out


def hsv(h: float, s: float = 1.0, v: float = 1.0) -> Color:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return (round(r * 255), round(g * 255), round(b * 255))


def mix(a: Color, b: Color, k: float) -> Color:
    k = max(0.0, min(1.0, k))
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))  # type: ignore[return-value]


def scale(c: Color, k: float) -> Color:
    return tuple(max(0, min(255, round(v * k))) for v in c)  # type: ignore[return-value]


def vgradient(w: int, h: int, top: Color, bottom: Color) -> Image.Image:
    """A picture shading from one color at the top to another at the bottom."""
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w - 1, y)], fill=mix(top, bottom, y / max(1, h - 1)))
    return img


def text(draw: ImageDraw.ImageDraw, s: str, x: int, y: int, color: Color,
         font: BitmapFont = FONT_5X7, spacing: int | None = None) -> int:
    """Draw text in one of the panel's bitmap fonts. Returns its width."""
    spacing = font.spacing if spacing is None else spacing
    cursor = x
    for ch in s:
        cols = font.glyph(ch)
        for cx, bits in enumerate(cols):
            yy = 0
            while bits:
                if bits & 1:
                    draw.point((cursor + cx, y + yy), fill=color)
                bits >>= 1
                yy += 1
        cursor += len(cols) + spacing
    return cursor - x - spacing if s else 0


def text_width(s: str, font: BitmapFont = FONT_5X7) -> int:
    return font.text_width(s)


def text_image(s: str, color: Color, font: BitmapFont = FONT_5X7) -> Image.Image:
    """Text as an RGBA sprite (drawn once, pasted every frame)."""
    w = max(1, font.text_width(s))
    img = Image.new("RGBA", (w, font.height), (0, 0, 0, 0))
    text(ImageDraw.Draw(img), s, 0, 0, color + (255,) if len(color) == 3 else color, font)  # type: ignore[operator]
    return img


def is_night(hour: float) -> bool:
    return hour >= 20.5 or hour < 6.5


def sky_colors(hour: float) -> tuple[Color, Color]:
    """(top, horizon) sky colors for the time of day, dim enough for LEDs."""
    if 7.5 <= hour < 17.5:
        return (20, 60, 140), (70, 130, 200)          # day
    if 6.5 <= hour < 7.5 or 17.5 <= hour < 19.5:
        return (40, 30, 90), (210, 100, 40)           # sunrise / sunset
    if 19.5 <= hour < 20.5 or 5.5 <= hour < 6.5:
        return (10, 10, 45), (70, 40, 90)             # dusk / dawn
    return (2, 2, 14), (12, 14, 40)                   # night


class Particles:
    """Sparks, confetti, smoke puffs: dots that move, fall and fade."""

    def __init__(self):
        self.items: list[list] = []   # [x, y, vx, vy, life, max_life, color, gravity]

    def add(self, x, y, vx, vy, life, color, gravity=0.0):
        self.items.append([x, y, vx, vy, life, life, color, gravity])

    def burst(self, rng: random.Random, x, y, n, colors, speed=30.0, life=0.8, gravity=20.0):
        for _ in range(n):
            a = rng.uniform(0, math.tau)
            v = rng.uniform(0.3, 1.0) * speed
            self.add(x, y, math.cos(a) * v, math.sin(a) * v * 0.7, rng.uniform(0.5, 1.0) * life,
                     rng.choice(colors), gravity)

    def step(self, dt: float):
        keep = []
        for p in self.items:
            p[4] -= dt
            if p[4] <= 0:
                continue
            p[3] += p[7] * dt
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            keep.append(p)
        self.items = keep

    def draw(self, draw: ImageDraw.ImageDraw):
        for x, y, _, _, life, max_life, color, _ in self.items:
            draw.point((round(x), round(y)), fill=scale(color, 0.3 + 0.7 * life / max_life))


def glyph_masks(font: BitmapFont = FONT_3X5, chars: str = "") -> list[Image.Image]:
    """Each character of a font as a 1-bit mask image (for pasting in any color)."""
    out = []
    for ch in chars:
        cols = font.glyph(ch)
        img = Image.new("1", (len(cols), font.height), 0)
        px = img.load()
        for x, bits in enumerate(cols):
            for y in range(font.height):
                if bits >> y & 1:
                    px[x, y] = 1
        out.append(img)
    return out
