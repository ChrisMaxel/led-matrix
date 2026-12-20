"""Generative animations: Conway's Game of Life, falling code, a fireplace, a lava lamp."""

from __future__ import annotations

import math
import os
from collections import deque
from datetime import date

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .sprites import Animation, glyph_masks, hsv, mix, paste, sprite


# -- Game of Life ----------------------------------------------------------------------

class Life(Animation):
    """Conway's Game of Life across the whole panel, wrapping at the edges. Each row is
    one big integer, so a generation is a few dozen bit operations (fast on a Pi).
    Cells leave fading trails; it reseeds when it settles down."""

    title = "Game of Life"
    GENERATION = 0.11       # seconds per generation

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.mask = (1 << width) - 1
        self.rows: list[int] = []
        self.seen: deque[int] = deque(maxlen=12)
        self.stale = 0
        self.wait = 0.0
        self.img = Image.new("RGB", (width, height))
        # A rainbow twice as wide as the panel; a window slides along it over time.
        self.rainbow = Image.new("RGB", (width * 2, height))
        d = ImageDraw.Draw(self.rainbow)
        for x in range(width * 2):
            d.line([(x, 0), (x, height - 1)], fill=hsv(x / width * 0.5, 0.75, 1.0))
        self.fade = [round(v * 0.55) for v in range(256)] * 3
        self._seed()
        self._show()

    def _seed(self):
        r = self.rng
        self.rows = [r.getrandbits(self.w) & (r.getrandbits(self.w) | r.getrandbits(self.w))
                     for _ in range(self.h)]
        self.seen.clear()
        self.stale = 0

    def _rot(self, v: int, k: int) -> int:
        k %= self.w
        return ((v << k) | (v >> (self.w - k))) & self.mask

    def _generation(self):
        rows, n, out = self.rows, self.h, []
        for y in range(n):
            a, b, c = rows[y - 1], rows[y], rows[(y + 1) % n]
            s0 = s1 = s2 = 0
            for v in (self._rot(a, 1), a, self._rot(a, -1), self._rot(b, 1), self._rot(b, -1),
                      self._rot(c, 1), c, self._rot(c, -1)):
                carry0 = s0 & v
                s0 ^= v
                carry1 = s1 & carry0
                s1 ^= carry0
                s2 |= carry1
            out.append(s1 & ~s2 & (s0 | b) & self.mask)   # 3 neighbors, or 2 and alive
        self.rows = out
        key = hash(tuple(out))
        alive = sum(r.bit_count() for r in out)
        if key in self.seen or alive < self.w * self.h * 0.02:
            self.stale += 1
        self.seen.append(key)
        if self.stale > 25:                       # stuck in a loop or nearly empty: sprinkle
            self._sprinkle()

    def _sprinkle(self):
        """Drop a few small patterns that grow (r-pentominoes, gliders) into the board."""
        shapes = [[(1, 0), (2, 0), (0, 1), (1, 1), (1, 2)],        # r-pentomino
                  [(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)],        # glider
                  [(0, 0), (1, 0), (2, 0), (2, 1), (1, 2)]]        # glider, other way
        for _ in range(max(2, self.w // 64)):
            ox, oy = self.rng.randrange(self.w), self.rng.randrange(self.h)
            for dx, dy in self.rng.choice(shapes):
                y = (oy + dy) % self.h
                self.rows[y] |= 1 << ((ox + dx) % self.w)
        self.stale = 0
        self.seen.clear()

    def _show(self):
        packed = b"".join(r.to_bytes(self.w // 8, "big") for r in self.rows)
        cells = Image.frombytes("1", (self.w, self.h), packed)
        self.img = self.img.point(self.fade)                      # trails fade out
        shift = int(self.t * 12) % self.w
        self.img.paste(self.rainbow.crop((shift, 0, shift + self.w, self.h)), (0, 0), cells)

    def step(self, dt):
        super().step(dt)
        self.wait += dt
        changed = False
        while self.wait >= self.GENERATION:
            self.wait -= self.GENERATION
            self._generation()
            changed = True
        if changed:
            self._show()

    def image(self):
        return self.img


# -- falling code ---------------------------------------------------------------------

class CodeRain(Animation):
    """Green characters raining down the panel, each drop with a bright head."""

    title = "Falling code"
    CELL_W, CELL_H = 4, 6

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.glyphs = glyph_masks(chars="0123456789ABCDEFHKLMNPRTUVXYZ+-:%")
        self.cols = width // self.CELL_W
        self.rows = height // self.CELL_H + 1
        self.img = Image.new("RGB", (width, height))
        self.drops = [self._new_drop(start=True) for _ in range(self.cols)]
        # Trails fade toward green.
        self.fade = ([round(v * 0.80) for v in range(256)] + [round(v * 0.93) for v in range(256)]
                     + [round(v * 0.82) for v in range(256)])
        self.since_fade = 0.0

    def _new_drop(self, start=False):
        r = self.rng
        return {"y": r.uniform(-self.rows * 2, self.rows) if start else r.uniform(-8, -1),
                "speed": r.uniform(4, 11), "cell": None}

    def step(self, dt):
        super().step(dt)
        self.since_fade += dt
        while self.since_fade >= 1 / 30:
            self.since_fade -= 1 / 30
            self.img = self.img.point(self.fade)
        d = self.img
        for c, drop in enumerate(self.drops):
            drop["y"] += drop["speed"] * dt
            cell = int(drop["y"])
            if cell != drop["cell"]:
                x = c * self.CELL_W
                if drop["cell"] is not None and 0 <= drop["cell"] < self.rows:
                    # the old head turns green
                    d.paste((40, 220, 90), (x, drop["cell"] * self.CELL_H),
                            self.rng.choice(self.glyphs))
                drop["cell"] = cell
                if 0 <= cell < self.rows:
                    g = self.rng.choice(self.glyphs)
                    d.paste((0, 0, 0), (x, cell * self.CELL_H, x + 3, cell * self.CELL_H + 5))
                    d.paste((200, 255, 210), (x, cell * self.CELL_H), g)
            if drop["y"] > self.rows + 6:
                self.drops[c] = self._new_drop()
        # Now and then a character in a trail changes.
        for _ in range(self.cols // 8):
            c, row = self.rng.randrange(self.cols), self.rng.randrange(self.rows)
            x, y = c * self.CELL_W, row * self.CELL_H
            if d.getpixel((x + 1, min(self.h - 1, y + 2)))[1] > 60:
                d.paste((0, 0, 0), (x, y, x + 3, y + 5))
                d.paste((30, 170, 70), (x, y), self.rng.choice(self.glyphs))

    def image(self):
        return self.img


# -- fireplace ------------------------------------------------------------------------

BRICK = (120, 45, 30)
MORTAR = (45, 20, 15)
LOG = (100, 55, 25)
LOG_END = (170, 110, 60)


class Fireplace(Animation):
    """A crackling fire in a brick fireplace, with stockings on the mantel in December.

    The fire is a 'heat' picture: every step it rises a row, blurs, and cools by a
    drifting noise pattern; new heat comes in along the bottom. Colors come from the heat.
    """

    title = "Fireplace"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        w, h = width, height
        side = max(6, min(48, w // 7))
        self.x0, self.x1 = side, w - side             # the opening
        self.top = 4                                  # the mantel
        self.heat = Image.new("L", (w, h))
        # Cooling: a noise pattern that rises with the flames, so dark streaks split the
        # fire into tongues. Twice the panel's height, wrapped around.
        noise = Image.frombytes("L", (w, h * 2), os.urandom(w * h * 2))
        noise = noise.filter(ImageFilter.GaussianBlur(0.7))
        self.noise = noise.point(lambda v: max(0, v - 102) * 2 // 5)
        self.noise_y = 0
        # The classic fire step: each pixel becomes the average of the three below it
        # and the one below those, then everything moves up a row.
        self.spread = ImageFilter.Kernel((3, 3), [0, 0, 0, 1, 1, 1, 0, 1, 0], scale=4)
        ramp = [(0, (0, 0, 0)), (40, (60, 5, 0)), (90, (170, 30, 0)), (140, (240, 90, 0)),
                (190, (255, 170, 20)), (235, (255, 235, 120)), (255, (255, 255, 220))]
        lut_r, lut_g, lut_b = [], [], []
        for v in range(256):
            for (a, ca), (b, cb) in zip(ramp, ramp[1:]):
                if a <= v <= b:
                    c = mix(ca, cb, (v - a) / (b - a))
                    break
            lut_r.append(c[0])
            lut_g.append(c[1])
            lut_b.append(c[2])
        self.luts = (lut_r, lut_g, lut_b)
        self.frame_img = self._frame()
        self.acc = 0.0
        self.sparks: list[list[float]] = []

    def _frame(self) -> Image.Image:
        """Bricks around the opening, the mantel, logs, and (in December) stockings."""
        w, h = self.w, self.h
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for y in range(0, h, 4):
            offset = 0 if (y // 4) % 2 == 0 else 4
            for x in range(-offset, w, 8):
                d.rectangle([x, y, x + 6, y + 2], fill=BRICK + (255,))
                d.line([(x, y + 3), (x + 7, y + 3)], fill=MORTAR + (255,))
                d.point((x + 7, y), fill=MORTAR + (255,))
        # cut the opening (arched corners)
        d.rectangle([self.x0, self.top + 1, self.x1 - 1, h - 1], fill=(0, 0, 0, 0))
        for k in range(3):
            d.point((self.x0 + k, self.top + 1 + (2 - k)), fill=BRICK + (255,))
            d.point((self.x1 - 1 - k, self.top + 1 + (2 - k)), fill=BRICK + (255,))
        d.rectangle([0, 0, w - 1, self.top - 1], fill=(90, 50, 30, 255))      # wooden mantel
        d.line([(0, self.top - 1), (w - 1, self.top - 1)], fill=(60, 30, 18, 255))
        # logs: a few stacked across the bottom of the opening
        span = self.x1 - self.x0
        for i in range(max(2, span // 40)):
            lx = self.x0 + 4 + i * (span - 8) // max(2, span // 40)
            lw = min(30, span // max(2, span // 40) - 2)
            d.rectangle([lx, h - 4, lx + lw, h - 2], fill=LOG + (255,))
            d.point((lx, h - 3), fill=LOG_END + (255,))
            d.point((lx + lw, h - 3), fill=LOG_END + (255,))
        if date.today().month == 12 and self.x0 >= 10:
            colors = [(220, 30, 40), (30, 160, 60), (220, 30, 40), (30, 160, 60)]
            spots = [self.x0 // 2 - 3, self.x1 + (self.w - self.x1) // 2 - 3]
            if span > 160:
                spots += [self.x0 + span // 3, self.x0 + 2 * span // 3]
            for n, sx in enumerate(spots):
                c = colors[n % len(colors)]
                st = sprite(["wwwww", "ccccc", "ccccc", "ccccc", "cccccc", "ccccccc", ".cccccc"],
                            {"w": (235, 235, 235), "c": c})
                paste(img, st, sx, self.top)
        return img

    def _burn(self):
        w, h = self.w, self.h
        # new heat along the bottom of the opening, flickering
        base = bytes(255 - b % 40 if b % 9 else 90 for b in os.urandom(w * 2))
        bottom = Image.frombytes("L", (w, 2), base)
        if not hasattr(self, "_bottom_mask"):
            self._bottom_mask = Image.new("L", (w, 2), 0)
            ImageDraw.Draw(self._bottom_mask).rectangle([self.x0 + 3, 0, self.x1 - 4, 1], fill=255)
        self.heat.paste(bottom, (0, h - 2), self._bottom_mask)
        spread = self.heat.filter(self.spread)
        heat = Image.new("L", (w, h))
        heat.paste(spread.crop((0, 1, w, h)), (0, 0))                      # rise one row
        self.noise_y = (self.noise_y - 1) % h
        cool = self.noise.crop((0, self.noise_y, w, self.noise_y + h))
        self.heat = ImageChops.subtract(heat, cool)
        if self.rng.random() < 0.15:                                       # a spark pops
            self.sparks.append([self.rng.uniform(self.x0 + 6, self.x1 - 6), h - 6,
                                self.rng.uniform(-6, 6), self.rng.uniform(-28, -14), 1.0])

    def step(self, dt):
        super().step(dt)
        self.acc += dt
        while self.acc >= 1 / 30:
            self.acc -= 1 / 30
            self._burn()
        for s in self.sparks:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] -= dt * 1.2
        self.sparks = [s for s in self.sparks if s[4] > 0 and s[1] > self.top + 1]

    def image(self):
        r, g, b = (self.heat.point(lut) for lut in self.luts)
        img = Image.merge("RGB", (r, g, b))
        d = ImageDraw.Draw(img)
        for x, y, _, _, life in self.sparks:
            d.point((round(x), round(y)), fill=mix((120, 30, 0), (255, 220, 120), life))
        img.paste(self.frame_img, (0, 0), self.frame_img)
        return img


# -- lava lamp ------------------------------------------------------------------------

LAVA_THEMES = [
    ((255, 90, 10), (255, 200, 40), (40, 4, 20)),       # orange in red
    ((240, 40, 160), (255, 160, 230), (20, 0, 40)),     # pink in purple
    ((30, 220, 160), (180, 255, 220), (0, 18, 40)),     # teal in blue
    ((120, 80, 255), (200, 170, 255), (10, 0, 30)),     # violet
]


class LavaLamp(Animation):
    """Glowing blobs that drift, stretch, merge and split, like a lava lamp on its side.
    Each blob adds a soft glow to a 'field'; where the field is strong enough is blob."""

    title = "Lava lamp"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        n = max(4, min(14, width // 30))
        self.blobs = []
        for _ in range(n):
            r = rng.uniform(5.5, 10.5)
            self.blobs.append({"x": rng.uniform(0, width), "r": r, "vx": rng.uniform(-6, 6),
                               "phase": rng.uniform(0, math.tau), "speed": rng.uniform(0.25, 0.6)})
        self.sprites: dict[int, Image.Image] = {}
        self.theme = rng.randrange(len(LAVA_THEMES))
        self._luts()
        self.bg = None

    def _sprite(self, r: float) -> Image.Image:
        key = round(r * 2)
        if key not in self.sprites:
            rr = key / 2
            size = int(rr * 3) * 2 + 1
            img = Image.new("L", (size, size))
            px = img.load()
            c = size // 2
            for y in range(size):
                for x in range(size):
                    d2 = (x - c) ** 2 + (y - c) ** 2
                    px[x, y] = min(255, round(110 * rr * rr / max(1.0, d2)))
            self.sprites[key] = img
        return self.sprites[key]

    def _luts(self):
        body, edge, back = LAVA_THEMES[self.theme]
        luts = ([], [], [])
        for v in range(256):
            if v < 85:
                c = mix(back, mix(back, body, 0.35), v / 85)                   # glow around blobs
            elif v < 105:
                c = mix(body, edge, 0.6)                                       # bright rim
            else:
                c = mix(body, edge, min(1.0, (v - 105) / 300))
            for i in range(3):
                luts[i].append(c[i])
        self.luts = luts

    def step(self, dt):
        super().step(dt)
        for b in self.blobs:
            b["phase"] += b["speed"] * dt
            b["x"] += b["vx"] * dt
            if b["x"] < -b["r"] or b["x"] > self.w + b["r"]:
                b["vx"] = -b["vx"]

    def image(self):
        field = Image.new("L", (self.w, self.h))
        for b in self.blobs:
            spr = self._sprite(b["r"])
            # rise and sink, pausing a little at the top and bottom like warm wax
            y = self.h / 2 + (self.h / 2 + 2) * math.sin(b["phase"]) * 0.9
            x0, y0 = round(b["x"]) - spr.width // 2, round(y) - spr.height // 2
            box = (x0, y0, x0 + spr.width, y0 + spr.height)
            region = field.crop(box)
            field.paste(ImageChops.add(region, spr), box)
        r, g, b = (field.point(lut) for lut in self.luts)
        return Image.merge("RGB", (r, g, b))
