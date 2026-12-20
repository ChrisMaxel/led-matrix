"""More scenes for the pixel-art screen, like the city skyline: mountains, a beach at
sunset, the desert at night, a snowy village, the northern lights, and a synthwave grid.

Each is built from layers made once when it starts (sky, ridges, houses, trees) that
slide past at different speeds, with a few small moving things on top (stars, snow,
birds, waves), so it's quick to draw even on a Raspberry Pi.
"""

from __future__ import annotations

import math
from datetime import date, datetime

from PIL import Image, ImageChops, ImageDraw

from .sprites import Animation, Particles, hsv, mix, paste, scale, sprite, vgradient


def _hour() -> float:
    now = datetime.now()
    return now.hour + now.minute / 60


def ridge(span: int, base: float, amp: float, rng, terms: int = 4) -> list[float]:
    """Heights for a hill or mountain line that repeats seamlessly every `span` pixels."""
    waves = [(rng.randint(1, 3) * (k + 1), rng.uniform(0, math.tau), amp / (k + 1.2)) for k in range(terms)]
    return [base - sum(a * math.sin(math.tau * f * x / span + p) for f, p, a in waves) for x in range(span)]


def layer(span: int, heights: list[float], color, h: int = 32, cap=None, cap_depth: int = 0) -> Image.Image:
    """A see-through layer filled below the heights (with an optional snowy or sunlit top)."""
    img = Image.new("RGBA", (span, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for x, top in enumerate(heights):
        top = max(0, round(top))
        d.line([(x, top), (x, h - 1)], fill=color + (255,))
        if cap and cap_depth:
            d.line([(x, top), (x, min(h - 1, top + cap_depth - 1))], fill=cap + (255,))
    return img


def scrolled(src: Image.Image, offset: float, width: int) -> Image.Image:
    """A window of a repeating layer, `offset` pixels along."""
    span = src.width
    off = int(offset) % span
    out = Image.new(src.mode, (width, src.height), (0, 0, 0, 0) if src.mode == "RGBA" else (0, 0, 0))
    out.paste(src.crop((off, 0, min(span, off + width), src.height)), (0, 0))
    if span - off < width:
        out.paste(src.crop((0, 0, width - (span - off), src.height)), (span - off, 0))
    return out


class Scape(Animation):
    """Sky + layers sliding past at their own speeds + small moving things."""

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.span = max(width * 2, 400)
        self.layers: list[tuple[Image.Image, float]] = []      # (layer, pixels per second)
        self.sky = vgradient(width, height, (0, 0, 0), (0, 0, 0))
        self.stars: list[tuple[int, int, float]] = []

    def backdrop(self):
        return self.sky

    def add_stars(self, count: int, bottom: int = 20):
        self.stars = [(self.rng.randrange(self.w), self.rng.randrange(bottom), self.rng.uniform(0, 6))
                      for _ in range(count)]

    def base_image(self) -> Image.Image:
        img = self.sky.copy()
        d = ImageDraw.Draw(img)
        for x, y, p in self.stars:
            b = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self.t * 2.2 + p))
            d.point((x, y), fill=scale((210, 210, 255), b))
        return img

    def draw_layers(self, img: Image.Image) -> None:
        for lay, speed in self.layers:
            part = scrolled(lay, self.t * speed, self.w)
            img.paste(part, (0, 0), part)


# -- mountains --------------------------------------------------------------------------------

class Mountains(Scape):
    """Three mountain ranges sliding past at different speeds, snow on the far peaks: blue
    sky by day, a sunset in the evening, stars and the moon at night. Birds fly over."""

    title = "Mountains"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        hour = _hour()
        self.night = hour >= 20.5 or hour < 6
        sunset = 16.5 <= hour < 20.5 or 6 <= hour < 7.5
        r, s = rng, self.span
        if self.night:
            self.sky = vgradient(width, height, (2, 3, 18), (20, 22, 55))
            far, mid, near, snow = (28, 30, 60), (16, 18, 38), (6, 8, 18), (120, 125, 160)
            self.add_stars(width // 5)
        elif sunset:
            self.sky = vgradient(width, height, (40, 20, 90), (255, 120, 40))
            far, mid, near, snow = (120, 60, 110), (70, 30, 70), (30, 12, 35), (255, 180, 150)
        else:
            self.sky = vgradient(width, height, (25, 80, 190), (130, 190, 255))
            far, mid, near, snow = (90, 110, 160), (50, 80, 90), (25, 60, 40), (240, 240, 255)
        d = ImageDraw.Draw(self.sky)
        if self.night:
            mx = self.core_x(0.7)
            d.ellipse([mx, 3, mx + 6, 9], fill=(240, 235, 205))
        elif sunset:
            sx = self.core_x(0.6)
            d.ellipse([sx, 13, sx + 12, 25], fill=(255, 200, 90))
        far_h = ridge(s, 14, 7, r, 5)
        self.layers = [(layer(s, far_h, far, cap=snow, cap_depth=2), 2.0),
                       (layer(s, ridge(s, 20, 5, r, 4), mid), 5.0)]
        near_h = ridge(s, 26, 3, r, 3)
        near_layer = layer(s, near_h, near)
        nd = ImageDraw.Draw(near_layer)
        for x in range(r.randrange(8), s, r.randint(7, 13)):           # pines on the near hills
            top = round(near_h[x % s]) - r.randint(5, 9)
            nd.polygon([(x - 3, top + 8), (x, top), (x + 3, top + 8)], fill=near + (255,))
        self.layers.append((near_layer, 10.0))
        self.birds: list[list[float]] = []
        self.next_bird = r.uniform(1, 4)

    def step(self, dt):
        super().step(dt)
        if not self.night:
            self.next_bird -= dt
            if self.next_bird <= 0:
                self.next_bird = self.rng.uniform(4, 9)
                self.birds.append([self.w + 4.0, self.rng.uniform(3, 12), self.rng.uniform(0, 6)])
            for b in self.birds:
                b[0] -= 14 * dt
            self.birds = [b for b in self.birds if b[0] > -6]

    def image(self):
        img = self.base_image()
        self.draw_layers(img)
        d = ImageDraw.Draw(img)
        for x, y, p in self.birds:
            flap = 1 if math.sin(self.t * 9 + p) > 0 else 0
            c = (20, 20, 30)
            d.point((round(x), round(y)), fill=c)
            d.point((round(x) - 1, round(y) - flap), fill=c)
            d.point((round(x) + 1, round(y) - flap), fill=c)
        return img


# -- beach ------------------------------------------------------------------------------------------

PALM = sprite([
    "...ggg...ggg....",
    "..g...g.g...gg..",
    ".g.....ggg.....g",
    "g.....g.t.g.....",
    ".....g..t..g....",
    "....g...t...g...",
    "........t.......",
    ".......t........",
    ".......t........",
    ".......t........",
    "......t.........",
    "......t.........",
    "......t.........",
    "......t.........",
    ".....t..........",
    ".....t..........",
    ".....t..........",
    ".....t..........",
    ".....t..........",
    "....tt..........",
    "....tt..........",
    "...ttt..........",
], {"g": (8, 30, 12), "t": (25, 16, 10)})
BOAT = sprite(["...w....", "...ww...", "...www..", "...wwww.", "bbbbbbbb", ".bbbbbb."],
              {"w": (40, 30, 40), "b": (25, 20, 25)})


class Beach(Scape):
    """The sun setting over the ocean: a golden path on the water, waves rolling in, palm
    trees, a sailboat drifting by and gulls overhead."""

    title = "Beach sunset"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.horizon = 18
        sky = vgradient(width, self.horizon, (50, 20, 90), (255, 140, 50))
        sea = vgradient(width, height - self.horizon, (40, 40, 110), (10, 20, 60))
        self.sky = Image.new("RGB", (width, height))
        self.sky.paste(sky, (0, 0))
        self.sky.paste(sea, (0, self.horizon))
        self.sun_x = self.core_x(rng.uniform(0.45, 0.65))
        d = ImageDraw.Draw(self.sky)
        for y in range(3, self.horizon - 3, 4):                         # a few thin clouds
            if rng.random() < 0.6:
                cx = rng.uniform(0, width)
                d.line([(cx, y), (cx + rng.randint(12, 30), y)], fill=(255, 150, 120))
        self.palms = [(round(self.core_x(rng.uniform(0.0, 0.1))), rng.uniform(0, 6)),
                      (round(self.core_x(rng.uniform(0.85, 0.94))), rng.uniform(0, 6))]
        self.boat = rng.uniform(0, width)
        self.gulls = [[rng.uniform(0, width), rng.uniform(2, 10), rng.uniform(0, 6)] for _ in range(2)]

    def step(self, dt):
        super().step(dt)
        self.boat = (self.boat + 3 * dt) % (self.w + 20)
        for g in self.gulls:
            g[0] = (g[0] - 9 * dt) % (self.w + 10)

    def image(self):
        img = self.sky.copy()
        d = ImageDraw.Draw(img)
        sink = min(6.0, self.t * 0.25)                                    # the sun slowly sets
        sx, sy = self.sun_x, self.horizon - 7 + sink
        d.ellipse([sx - 7, sy - 7, sx + 7, sy + 7], fill=(255, 190, 70))
        img.paste(self.sky.crop((0, self.horizon, self.w, self.h)), (0, self.horizon))   # the sun goes behind the sea
        for y in range(self.horizon + 1, self.h):                         # its golden path on the water
            spread = 2 + (y - self.horizon) * 0.8
            for k in range(3):
                x = sx + math.sin(self.t * 2 + y * 1.7 + k * 2) * spread
                if (y + k + int(self.t * 3)) % 3 == 0:
                    d.line([(x - 1, y), (x + 1, y)], fill=(255, 170, 60))
        for y in range(self.horizon + 2, self.h, 3):                      # waves
            off = (self.t * (4 + y * 0.3)) % 12
            for x in range(-12, self.w, 12):
                d.line([(x + off, y), (x + off + 3, y)], fill=(70, 90, 170))
        paste(img, BOAT, self.boat - 10, self.horizon - 5)
        for x, y, p in self.gulls:
            flap = 1 if math.sin(self.t * 8 + p) > 0 else 0
            d.point((round(x) - 1, round(y) - flap), fill=(30, 20, 40))
            d.point((round(x), round(y)), fill=(30, 20, 40))
            d.point((round(x) + 1, round(y) - flap), fill=(30, 20, 40))
        for px, p in self.palms:
            sway = round(math.sin(self.t * 0.8 + p))
            paste(img, PALM, px + sway, self.h - PALM.height)
        return img


# -- desert -----------------------------------------------------------------------------------------

def _cactus(h: int) -> Image.Image:
    """A saguaro, h tall, with two arms."""
    w = 7
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = (20, 60, 30, 255)
    d.rectangle([2, 0, 4, h - 1], fill=c)
    d.rectangle([0, h // 3, 1, h // 3 + 3], fill=c)
    d.rectangle([0, h // 3 + 3, 2, h // 3 + 4], fill=c)
    d.rectangle([5, h // 4, 6, h // 4 + 3], fill=c)
    d.rectangle([4, h // 4 + 3, 6, h // 4 + 4], fill=c)
    return img


class Desert(Scape):
    """The desert at night: a huge moon, a sky full of stars, mesas on the horizon,
    saguaro cacti, shooting stars and the odd tumbleweed."""

    title = "Desert night"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.sky = vgradient(width, height, (4, 6, 28), (70, 45, 100))
        d = ImageDraw.Draw(self.sky)
        mx = self.core_x(rng.uniform(0.6, 0.85))
        d.ellipse([mx, 2, mx + 11, 13], fill=(235, 225, 190))
        d.point((mx + 4, 6), fill=(200, 190, 160))
        d.point((mx + 7, 9), fill=(200, 190, 160))
        self.add_stars(width // 3, 18)
        s, r = self.span, rng
        mesa = [24.0] * s
        x = 0
        while x < s:                                                    # flat-topped mesas
            w = r.randint(20, 50)
            if r.random() < 0.6:
                top = r.uniform(12, 19)
                for k in range(w):
                    edge = min(k, w - 1 - k)
                    mesa[(x + k) % s] = top + max(0, 3 - edge) * 1.5
            x += w + r.randint(10, 40)
        self.layers = [(layer(s, mesa, (16, 8, 22)), 2.0)]
        dunes = layer(s, ridge(s, 28, 1.5, r, 3), (60, 35, 25))
        for cx in range(r.randrange(20), s, r.randint(30, 60)):
            cac = _cactus(r.randint(10, 15))
            dunes.paste(cac, (cx, 29 - cac.height), cac)
        self.layers.append((dunes, 6.0))
        self.shooting: list[float] | None = None
        self.next_shot = r.uniform(2, 5)
        self.weed: list[float] | None = None

    def step(self, dt):
        super().step(dt)
        self.next_shot -= dt
        if self.next_shot <= 0 and self.shooting is None:
            self.shooting = [self.rng.uniform(self.w * 0.2, self.w), self.rng.uniform(0, 6), 0.0]
            self.next_shot = self.rng.uniform(4, 9)
        if self.shooting:
            self.shooting[2] += dt
            if self.shooting[2] > 0.8:
                self.shooting = None
        if self.weed is None and self.rng.random() < dt * 0.1:
            self.weed = [self.w + 4.0, 0.0]
        if self.weed:
            self.weed[0] -= 22 * dt
            self.weed[1] += dt
            if self.weed[0] < -6:
                self.weed = None

    def image(self):
        img = self.base_image()
        d = ImageDraw.Draw(img)
        if self.shooting:
            sx, sy, age = self.shooting
            for k in range(8):
                d.point((round(sx - age * 70 + k * 1.5), round(sy + age * 22 - k * 0.5)),
                        fill=scale((255, 255, 230), 1 - k / 8))
        self.draw_layers(img)
        if self.weed:
            x, age = self.weed
            y = 26 - abs(math.sin(age * 5)) * 3
            d.ellipse([x - 2, y - 2, x + 2, y + 2], outline=(120, 90, 50))
        return img


# -- snowy village ------------------------------------------------------------------------------------

class Winter(Scape):
    """A snowy village at night: snow falling, warm windows, smoke from the chimneys, pines
    under snow, and in December a sleigh crossing the moon."""

    title = "Snowy village"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.sky = vgradient(width, height, (5, 8, 30), (30, 40, 80))
        d = ImageDraw.Draw(self.sky)
        self.moon = (self.core_x(rng.uniform(0.15, 0.4)), 4)
        d.ellipse([self.moon[0], 3, self.moon[0] + 8, 11], fill=(240, 240, 215))
        self.add_stars(width // 6, 14)
        s, r = self.span, rng
        hills = layer(s, ridge(s, 22, 2.5, r, 3), (150, 165, 200))
        hd = ImageDraw.Draw(hills)
        self.chimneys: list[int] = []
        x = r.randrange(6, 20)
        while x < s - 20:
            if r.random() < 0.55:                                       # a house
                w, h = r.randint(10, 15), r.randint(7, 9)
                top = 27 - h
                wall = r.choice([(120, 40, 40), (60, 80, 120), (110, 85, 50), (60, 100, 70)])
                hd.rectangle([x, top, x + w, 27], fill=wall + (255,))
                hd.polygon([(x - 2, top), (x + w // 2, top - 5), (x + w + 2, top)], fill=(230, 235, 255, 255))
                for wx in range(x + 2, x + w - 2, 4):
                    hd.rectangle([wx, top + 2, wx + 1, top + 3], fill=(255, 210, 110, 255))
                hd.rectangle([x + w - 4, top - 6, x + w - 3, top - 2], fill=(70, 50, 50, 255))
                self.chimneys.append(x + w - 4)
                x += w + r.randint(6, 14)
            else:                                                       # a snowy pine
                th = r.randint(8, 13)
                hd.polygon([(x - 4, 26), (x, 26 - th), (x + 4, 26)], fill=(20, 70, 45, 255))
                hd.line([(x - 2, 26 - th // 2), (x + 2, 26 - th // 2)], fill=(230, 235, 255, 255))
                hd.point((x, 26 - th), fill=(230, 235, 255, 255))
                x += r.randint(6, 12)
        hd.rectangle([0, 28, s, 31], fill=(200, 210, 240, 255))
        self.layers = [(layer(s, ridge(s, 17, 3, r, 4), (70, 80, 120), cap=(200, 210, 240), cap_depth=1), 1.5),
                       (hills, 4.0)]
        self.snow = [[r.uniform(0, width), r.uniform(0, height), r.uniform(4, 9), r.uniform(0, 6)]
                     for _ in range(width // 4)]
        self.smoke = Particles()
        self.puff = 0.0
        self.sleigh = -40.0 if date.today().month == 12 else None

    def step(self, dt):
        super().step(dt)
        for f in self.snow:
            f[1] += f[2] * dt
            f[0] += math.sin(self.t + f[3]) * 4 * dt - 1.5 * dt
            if f[1] > self.h:
                f[0], f[1] = self.rng.uniform(0, self.w + 10), -1.0
        self.puff -= dt
        if self.puff <= 0:
            self.puff = 0.35
            off = int(self.t * 4.0) % self.span
            for cx in self.chimneys:
                x = (cx - off) % self.span
                if 0 <= x < self.w:
                    self.smoke.add(x + 0.5, 16, self.rng.uniform(-2, 2), self.rng.uniform(-5, -3), 2.5, (110, 110, 130))
        self.smoke.step(dt)
        if self.sleigh is not None:
            self.sleigh += 14 * dt
            if self.sleigh > self.w + 60:
                self.sleigh = -200.0

    def image(self):
        img = self.base_image()
        d = ImageDraw.Draw(img)
        if self.sleigh is not None and -40 < self.sleigh < self.w + 40:
            sx, sy = self.sleigh, 6 + math.sin(self.sleigh / 30) * 2
            for k in range(3):                                          # reindeer
                d.rectangle([sx + 14 + k * 6, sy, sx + 17 + k * 6, sy + 1], fill=(40, 30, 30))
                d.point((sx + 18 + k * 6, sy - 1), fill=(40, 30, 30))
            d.point((sx + 32, sy), fill=(255, 40, 40))                  # a red nose up front
            d.rectangle([sx, sy, sx + 8, sy + 3], fill=(150, 20, 20))
            d.line([(sx + 8, sy + 1), (sx + 14, sy + 1)], fill=(120, 100, 60))
        self.draw_layers(img)
        self.smoke.draw(d)
        for x, y, _, _ in self.snow:
            d.point((round(x), round(y)), fill=(235, 240, 255))
        return img


# -- northern lights ----------------------------------------------------------------------------------

class Aurora(Scape):
    """The northern lights rippling over a pine forest, reflected in a still lake."""

    title = "Northern lights"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.sky = vgradient(width, height, (0, 2, 14), (6, 12, 30))
        self.add_stars(width // 4, 20)
        self.top_h = 21                                                   # sky and lights above, lake below
        glow = Image.new("RGB", (width, self.top_h))
        gd = ImageDraw.Draw(glow)
        for y in range(self.top_h):                                       # pink tops fading to green
            k = y / (self.top_h - 1)
            gd.line([(0, y), (width - 1, y)], fill=mix((170, 60, 200), (40, 255, 140), min(1.0, k * 1.6)))
        self.glow = glow
        # Broad bands, and finer folds that make the curtains.
        self.shape = [(rng.uniform(0.015, 0.04), rng.uniform(0.5, 0.9), rng.uniform(0, 6)) for _ in range(2)] +                      [(rng.uniform(0.08, 0.2), rng.uniform(0.3, 0.6), rng.uniform(0, 6)) for _ in range(3)]
        s, r = self.span, rng
        forest = Image.new("RGBA", (s, height), (0, 0, 0, 0))
        fd = ImageDraw.Draw(forest)
        for x in range(0, s, r.randint(3, 5)):
            th = r.randint(5, 10)
            fd.polygon([(x - 3, self.top_h), (x, self.top_h - th), (x + 3, self.top_h)], fill=(4, 14, 10, 255))
        fd.rectangle([0, self.top_h, s, self.top_h], fill=(4, 14, 10, 255))
        self.layers = [(forest, 3.0)]

    def _curtain(self) -> Image.Image:
        """How bright the lights are in each column right now, as a picture."""
        w, h, t = self.w, self.top_h, self.t
        total = sum(a for _, a, _ in self.shape)

        def bright(x):
            v = sum(a * (0.5 + 0.5 * math.sin(x * f + t * (0.4 + f * 4) + p)) for f, a, p in self.shape) / total
            return min(1.0, max(0.0, (v - 0.33) * 2.6) ** 1.3)     # dark gaps between bright curtains

        row = bytes(max(0, min(255, round(255 * bright(x)))) for x in range(w))
        strength = Image.frombytes("L", (w, 1), row).resize((w, h), Image.BILINEAR)
        fade = Image.new("L", (1, h))                                     # the lights fade at their bottom
        fade.putdata([round(255 * min(1.0, (h - y) / 6) * (0.6 + 0.4 * y / h)) for y in range(h)])
        mask = ImageChops.multiply(strength, fade.resize((w, h)))
        lights = Image.new("RGB", (w, h))
        lights.paste(self.glow, (0, 0), mask)
        return lights

    def image(self):
        img = self.base_image()
        lights = self._curtain()
        img.paste(ImageChops.add(img.crop((0, 0, self.w, self.top_h)), lights), (0, 0))
        self.draw_layers(img)
        reflection = lights.transpose(Image.FLIP_TOP_BOTTOM).point(lambda v: v // 3)
        lake = Image.new("RGB", (self.w, self.h - self.top_h - 1), (2, 6, 20))
        part = reflection.crop((0, 0, self.w, lake.height))
        for y in range(lake.height):                                      # ripples
            shift = round(math.sin(self.t * 2 + y * 1.3) * 1.5)
            lake.paste(part.crop((0, y, self.w, y + 1)), (shift, y))
        img.paste(lake, (0, self.top_h + 1))
        return img


# -- synthwave ------------------------------------------------------------------------------------------

class Synthwave(Scape):
    """A retro 80s sunset: a striped sun sinking behind neon mountains and a glowing grid
    rushing toward you."""

    title = "Synthwave"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.horizon = 15
        self.sky = Image.new("RGB", (width, height))
        self.sky.paste(vgradient(width, self.horizon, (20, 0, 50), (170, 20, 120)), (0, 0))
        self.sky.paste(vgradient(width, height - self.horizon, (25, 0, 40), (5, 0, 15)), (0, self.horizon))
        self.add_stars(width // 6, 10)
        sun = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sun)
        for y in range(24):
            c = mix((255, 230, 60), (255, 40, 150), y / 23)
            half = math.sqrt(max(0.0, 144 - (y - 11.5) ** 2))
            if y > 12 and (y - 12) % 3 == 0:
                continue                                                   # the stripes
            sd.line([(12 - half, y), (12 + half - 1, y)], fill=c + (255,))
        self.sun = sun
        s = self.span
        peaks = ridge(s, self.horizon - 3, 4, rng, 4)
        mount = Image.new("RGBA", (s, height), (0, 0, 0, 0))
        md = ImageDraw.Draw(mount)
        for x, top in enumerate(peaks):
            top = round(top)
            md.line([(x, top), (x, self.horizon)], fill=(20, 0, 40, 255))
            md.point((x, top), fill=(0, 220, 255, 255))
        self.layers = [(mount, 3.0)]

    def image(self):
        img = self.base_image()
        paste(img, self.sun, round(self.core_x(0.5)) - 12, self.horizon - 16)
        self.draw_layers(img)
        d = ImageDraw.Draw(img)
        cx = self.core_x(0.5)
        for k in range(-30, 31):                                           # lines to the vanishing point
            x_far = cx + k * 6
            x_near = cx + k * 34
            d.line([(x_far, self.horizon + 1), (x_near, self.h - 1)], fill=(150, 0, 140))
        phase = (self.t * 0.8) % 1.0
        for n in range(8):                                                 # lines rushing toward you
            z = (n + 1 - phase) / 8
            y = self.horizon + 1 + (self.h - self.horizon) * z * z
            if self.horizon < y < self.h:
                d.line([(0, round(y)), (self.w - 1, round(y))], fill=mix((120, 0, 120), (255, 60, 220), z))
        d.line([(0, self.horizon + 1), (self.w - 1, self.horizon + 1)], fill=(255, 80, 200))
        return img
