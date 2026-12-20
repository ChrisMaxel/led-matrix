"""The strips that scroll in before a pixel-art animation and out after it, so it blends
into the ticker: bubbles before and after the aquarium, embers around the fire, stars
around the city, falling code around the code rain...

Each is a field of little moving things that gets denser toward the animation (and
thins out again after it).
"""

from __future__ import annotations

import math
import random

from PIL import ImageDraw

from .sprites import hsv, scale

KINDS = {"aquarium": "bubbles", "fire": "embers", "life": "cells", "code": "code", "lava": "blobs",
         "city": "stars", "mountains": "stars", "beach": "sparkle", "desert": "stars", "winter": "snow",
         "aurora": "stars", "synthwave": "stars", "runner": "coins", "space": "warp", "aliens": "stars",
         "bounce": "confetti", "gifs": "sparkle"}


def fade_strip(column, width: int, toward_right: bool, power: float = 1.7):
    """A strip that fades one column of colors (the animation's edge: water, sky) in
    from black (toward_right) or out to black. column: an RGB image 1 pixel wide."""
    from PIL import Image

    strip = column.resize((width, column.height), Image.NEAREST)
    mask = Image.new("L", (width, column.height))
    for x in range(width):
        k = (x + 1) / width if toward_right else 1 - x / width
        mask.paste(round(255 * k ** power), (x, 0, x + 1, column.height))
    out = Image.new("RGB", (width, column.height))
    out.paste(strip, (0, 0), mask)
    return out


class Transition:
    def __init__(self, kind: str, width: int, rng: random.Random, height: int = 32):
        self.kind, self.w, self.h = kind, width, height
        per = {"bubbles": 9, "stars": 22, "sparkle": 22}.get(kind, 30)
        count = max(8, width * height // per)
        self.parts = [(rng.uniform(0, width), rng.uniform(0, height), rng.uniform(0.6, 1.4),
                       rng.uniform(0, math.tau), rng.random()) for _ in range(count)]

    def draw(self, d: ImageDraw.ImageDraw, x0: int, t: float, toward_right: bool) -> None:
        """Draw the strip with its left edge at x0. toward_right: denser to the right (the
        intro, with the animation after it); else denser to the left (the outro)."""
        w, h = self.w, self.h
        for px, py, sp, ph, r in self.parts:
            k = px / w if toward_right else 1 - px / w
            if self.kind == "bubbles":
                if r > k ** 1.3 * 0.95 + 0.03:             # a few out front, a fizz right by the water
                    continue
            elif r > k * k * 1.1 + 0.05:
                continue                                   # sparser away from the animation
            x, y = x0 + px, py
            kind = self.kind
            if kind == "bubbles":
                y = (py - t * 7 * sp) % (h + 4) - 2
                if y > h - 4:
                    continue                               # not down in the sand
                x += math.sin(t * 2 + ph) * 0.9
                c = scale((150, 210, 255), 0.5 + 0.5 * k)
                if r < 0.12 + 0.1 * k:
                    d.ellipse([x - 1, y - 1, x + 1, y + 1], outline=c)
                else:
                    d.point((round(x), round(y)), fill=c)
            elif kind == "embers":
                y = (py - t * 11 * sp) % (h + 2)
                x += math.sin(t * 3 + ph) * 1.2
                heat = y / h
                c = (255, round(80 + 140 * heat), round(30 * heat))
                if math.sin(t * 9 + ph) > -0.3:
                    d.point((round(x), round(y)), fill=scale(c, 0.4 + 0.6 * k))
            elif kind == "cells":
                on = math.sin(t * 2.2 + ph) > 0.2
                if on:
                    d.point((round(x), round(y)), fill=hsv(px / w * 0.5 + t * 0.03, 0.7, 0.4 + 0.6 * k))
            elif kind == "code":
                col = round(px / 4) * 4
                y = (py + t * 6 * sp) % (h + 8) - 4
                for n in range(3):
                    d.point((x0 + col, round(y) - n), fill=scale((60, 255, 120), (1 - n / 3) * (0.35 + 0.65 * k)))
            elif kind == "blobs":
                y = py + math.sin(t * 0.8 + ph) * 3
                c = hsv(0.05 + 0.08 * math.sin(ph), 0.9, 0.5 + 0.5 * k)
                rad = 1 if r < 0.5 else 0.5
                d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=c)
            elif kind == "stars":
                b = 0.3 + 0.7 * (0.5 + 0.5 * math.sin(t * 3 * sp + ph))
                d.point((round(x), round(y)), fill=scale((215, 215, 255), b * (0.4 + 0.6 * k)))
            elif kind == "warp":
                x = x0 + (px - t * 45 * sp) % w
                d.line([(round(x), round(y)), (round(x) + 3, round(y))], fill=scale((220, 230, 255), 0.3 + 0.7 * k))
            elif kind == "coins":
                y = py + math.sin(t * 2 + ph) * 1.5
                width = abs(math.cos(t * 4 + ph))
                c = (255, 215, 40)
                d.line([(round(x - width), round(y)), (round(x + width), round(y))], fill=c)
                d.point((round(x), round(y) - 1), fill=c)
                d.point((round(x), round(y) + 1), fill=c)
            elif kind == "snow":
                y = (py + t * 6 * sp) % (h + 2) - 1
                x += math.sin(t * 1.3 + ph) * 1.5
                d.point((round(x), round(y)), fill=scale((235, 240, 255), 0.4 + 0.6 * k))
            elif kind == "confetti":
                y = (py + t * 8 * sp) % (h + 2)
                x += math.sin(t * 2 + ph) * 1.5
                d.point((round(x), round(y)), fill=hsv(ph / math.tau, 0.9, 0.5 + 0.5 * k))
            else:  # sparkle
                if math.sin(t * 4 * sp + ph) > 0.6:
                    d.point((round(x), round(y)), fill=scale((255, 255, 220), 0.5 + 0.5 * k))
