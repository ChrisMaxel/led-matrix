"""Scenes: an aquarium, a city skyline at night, and a train crossing the countryside."""

from __future__ import annotations

import math
from datetime import date, datetime

from PIL import Image, ImageDraw

from ...fonts import FONT_5X7
from .sprites import Animation, Particles, flip, is_night, paste, scale, sky_colors, sprite, text, vgradient


def _hour() -> float:
    now = datetime.now()
    return now.hour + now.minute / 60


# -- aquarium ---------------------------------------------------------------------------

def _fish_frames(rows: list[str], palette: dict) -> list[Image.Image]:
    """Two frames of a right-facing fish: as drawn, and with the tail ('t') tucked in."""
    tucked = [row.replace("t", ".", 1) if row.count("t") > 1 else row for row in rows]
    return [sprite(rows, palette), sprite(tucked, palette)]


FISH_ART = {
    "small": ["t..oo..",
              "tooooew",
              "t..oo.."],
    "medium": ["....ff....",
               "t..ooooo..",
               "tt.oooooew",
               "ttoooooooo",
               "t..bbbbbb.",
               "....bb...."],
    "striped": ["....ff....",
                "t..osoos..",
                "tt.osoosew",
                "ttoosoosoo",
                "t..osoos..",
                "....oo...."],
    "angel": ["...f...",
              "..ff...",
              ".ffoo..",
              "t.oooo.",
              "ttoooew",
              "t.oooo.",
              ".ffoo..",
              "..ff...",
              "...f..."],
}
FISH_COLORS = [
    {"o": (255, 140, 0), "b": (255, 200, 120), "f": (255, 100, 0), "t": (255, 110, 0), "e": (255, 255, 255),
     "w": (255, 255, 255), "s": (255, 255, 255)},
    {"o": (40, 160, 255), "b": (150, 220, 255), "f": (20, 90, 255), "t": (30, 120, 255), "e": (255, 255, 255),
     "w": (255, 255, 255), "s": (255, 230, 0)},
    {"o": (255, 220, 0), "b": (255, 250, 160), "f": (255, 160, 0), "t": (255, 190, 0), "e": (40, 40, 40),
     "w": (255, 255, 255), "s": (30, 30, 160)},
    {"o": (230, 40, 120), "b": (255, 150, 200), "f": (160, 30, 200), "t": (200, 40, 160), "e": (255, 255, 255),
     "w": (255, 255, 255), "s": (255, 255, 255)},
    {"o": (60, 220, 120), "b": (180, 255, 200), "f": (30, 160, 90), "t": (40, 190, 100), "e": (255, 255, 255),
     "w": (255, 255, 255), "s": (255, 80, 80)},
]
SHARK = sprite([
    "..........f...........",
    ".........ff...........",
    "t.......fff...........",
    "tt...gggggggggggggg...",
    ".ttggggggggggggggggwg.",
    "tt...bbbbbbbbbbbbbbbgg",
    "t........bb.....bb....",
], {"f": (90, 110, 130), "g": (110, 130, 150), "b": (200, 210, 220), "t": (90, 110, 130),
    "w": (255, 255, 255)})
SUB = sprite([
    "............pp......",
    "............p.......",
    ".........ttttt......",
    "...yyyyyyyyyyyyyyy..",
    "r.yywyywyywyyyyyyyy.",
    "rryyyyyyyyyyyyyyyyyy",
    "r.yyyyyyyyyyyyyyyyy.",
    "....yyyyyyyyyyyyy...",
], {"p": (150, 150, 160), "t": (230, 120, 20), "y": (255, 160, 30), "w": (150, 230, 255),
    "r": (170, 170, 180)})
JELLY = [sprite([".ppp.", "ppppp", "pwpwp", "p.p.p", ".p.p.", "p.p.p"],
                {"p": (200, 90, 255), "w": (255, 220, 255)}),
         sprite([".ppp.", "ppppp", "pwpwp", ".p.p.", "p.p.p", ".p.p."],
                {"p": (200, 90, 255), "w": (255, 220, 255)})]
CHEST = sprite([
    ".bbbbbbb.",
    "bggggggbb",
    "bbbbybbbb",
    "bwwwywwwb",
    "bwwwwwwwb",
], {"b": (120, 70, 20), "g": (230, 190, 40), "y": (255, 230, 80), "w": (160, 100, 40)})


class Aquarium(Animation):
    """A fish tank: fish of several kinds, swaying plants, bubbles from a treasure chest,
    now and then a shark (the fish scatter) or a submarine. At night the water darkens,
    fewer fish are about and some doze near the sand, and jellyfish glow."""

    title = "Aquarium"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.night = is_night(_hour())
        top, bottom = ((0, 10, 30), (0, 3, 12)) if self.night else ((0, 45, 100), (0, 14, 45))
        self.bg = vgradient(width, height, top, bottom)
        d = ImageDraw.Draw(self.bg)
        sand = (90, 75, 35) if self.night else (170, 140, 70)
        d.rectangle([0, height - 3, width - 1, height - 1], fill=sand)
        for x in range(0, width):
            if rng.random() < 0.35:
                d.point((x, height - rng.randint(1, 3)), fill=scale(sand, rng.uniform(0.6, 1.3)))
        for _ in range(max(2, width // 70)):                       # rocks
            rx, rw = rng.randrange(width), rng.randint(6, 12)
            d.pieslice([rx, height - 7, rx + rw, height + 3], 180, 360,
                       fill=(50, 50, 60) if self.night else (100, 100, 110))
        self.chest_x = round(self.core_x(rng.uniform(0.08, 0.85)))
        paste(self.bg, CHEST, self.chest_x, height - 7)
        self.plants = [(rng.randrange(width), rng.randint(6, 15), rng.uniform(0, math.tau),
                        rng.choice([(30, 170, 60), (60, 200, 90), (20, 120, 70)]))
                       for _ in range(max(4, width // 16))]
        self.fish = [self._new_fish(anywhere=True) for _ in range(max(3, width // (45 if self.night else 25)))]
        self.sleepers = []
        if self.night:
            for _ in range(max(1, width // 90)):
                kind = rng.choice(["small", "medium"])
                frames = _fish_frames(FISH_ART[kind], rng.choice(FISH_COLORS))
                self.sleepers.append({"img": frames[0], "x": rng.randrange(5, width - 15),
                                      "y": height - 4 - frames[0].height, "z": rng.uniform(0, 3)})
        self.jellies = [{"x": rng.uniform(0, width), "y": rng.uniform(4, 18), "p": rng.uniform(0, 6)}
                        for _ in range(max(1, width // 100))] if self.night else []
        self.bubbles: list[list[float]] = []
        self.shark: dict | None = None
        self.sub: dict | None = None
        self.next_visitor = rng.uniform(3, 9)

    def backdrop(self):
        return self.bg

    def _new_fish(self, anywhere=False):
        r = self.rng
        kind = r.choice(["small", "small", "medium", "striped", "angel"])
        frames = _fish_frames(FISH_ART[kind], r.choice(FISH_COLORS))
        right = r.random() < 0.5
        speed = r.uniform(5, 13) * (0.5 if self.night else 1)
        x = r.uniform(0, self.w) if anywhere else (-12 if right else self.w + 2)
        return {"frames": frames, "flipped": [flip(f) for f in frames], "x": x,
                "y": r.uniform(2, self.h - 6 - frames[0].height), "vx": speed if right else -speed,
                "bob": r.uniform(0, math.tau), "flee": 0.0}

    def step(self, dt):
        super().step(dt)
        r = self.rng
        for f in self.fish:
            boost = 3.0 if f["flee"] > 0 else 1.0
            f["flee"] = max(0.0, f["flee"] - dt)
            f["x"] += f["vx"] * boost * dt
            f["bob"] += dt * 2
            if f["x"] < -14 or f["x"] > self.w + 14:
                f.update(self._new_fish())
        # visitors: a shark or a submarine, now and then
        self.next_visitor -= dt
        if self.next_visitor <= 0 and not self.shark and not self.sub:
            self.next_visitor = r.uniform(12, 25)
            right = r.random() < 0.5
            if r.random() < 0.6:
                self.shark = {"x": -24.0 if right else self.w + 2.0, "vx": 22 if right else -22,
                              "y": r.uniform(4, self.h - 14)}
            else:
                self.sub = {"x": -22.0 if right else self.w + 2.0, "vx": 9 if right else -9,
                            "y": r.uniform(3, self.h - 15)}
        if self.shark:
            s = self.shark
            s["x"] += s["vx"] * dt
            for f in self.fish:                                 # nearby fish scatter
                if abs(f["x"] - s["x"] - 11) < 30 and f["flee"] <= 0:
                    f["flee"] = 1.5
                    if (f["vx"] > 0) != (f["x"] > s["x"] + 11):
                        f["vx"] = -f["vx"]
            if s["x"] < -30 or s["x"] > self.w + 30:
                self.shark = None
        if self.sub:
            self.sub["x"] += self.sub["vx"] * dt
            if self.sub["x"] < -30 or self.sub["x"] > self.w + 30:
                self.sub = None
            elif r.random() < dt * 2:
                self.bubbles.append([self.sub["x"] + (0 if self.sub["vx"] > 0 else 20), self.sub["y"] + 5,
                                     r.uniform(0, 6)])
        # bubbles from the chest
        if r.random() < dt * 1.5:
            self.bubbles.append([self.chest_x + 4 + r.uniform(-1, 1), self.h - 8, r.uniform(0, 6)])
        for b in self.bubbles:
            b[1] -= dt * 9
            b[2] += dt * 4
        self.bubbles = [b for b in self.bubbles if b[1] > 0]
        for j in self.jellies:
            j["p"] += dt
            j["y"] += math.sin(j["p"] * 1.3) * dt * 2.5
            j["x"] += dt * 1.5

    def image(self):
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        if not self.night:                                       # shimmer at the surface
            for x in range(0, self.w, 3):
                if math.sin(x * 0.7 + self.t * 3) > 0.6:
                    d.point((x, 0), fill=(60, 120, 190))
        for px, height, phase, color in self.plants:
            for k in range(height):
                sway = math.sin(self.t * 1.6 + phase + k * 0.45) * (k / height) * 2.2
                d.point((round(px + sway), self.h - 3 - k), fill=scale(color, 0.5 if self.night else 1))
        for s in self.sleepers:
            paste(img, s["img"], s["x"], s["y"])
            phase = (self.t + s["z"]) % 3
            if phase < 2:
                text(d, "z", round(s["x"] + 8 + phase), round(s["y"] - 5 - phase * 2), (120, 140, 200),
                     FONT_5X7)
        for j in self.jellies:
            paste(img, JELLY[int(j["p"] * 2) % 2], j["x"] % (self.w + 10) - 5, j["y"])
        if self.sub:
            s = self.sub
            img_s = SUB if s["vx"] > 0 else flip(SUB)
            if self.night:                                       # headlight beam
                front = s["x"] + (20 if s["vx"] > 0 else 0)
                tip = front + (40 if s["vx"] > 0 else -40)
                d.polygon([(front, s["y"] + 5), (tip, s["y"] - 4), (tip, s["y"] + 14)], fill=(20, 40, 60))
            paste(img, img_s, s["x"], s["y"])
        for f in self.fish:
            frame = int(self.t * 4 + f["bob"]) % 2
            spr = f["frames"][frame] if f["vx"] > 0 else f["flipped"][frame]
            paste(img, spr, f["x"], f["y"] + math.sin(f["bob"]) * 0.8)
        if self.shark:
            paste(img, SHARK if self.shark["vx"] > 0 else flip(SHARK), self.shark["x"], self.shark["y"])
        for x, y, wob in self.bubbles:
            d.point((round(x + math.sin(wob) * 0.8), round(y)), fill=(150, 200, 255))
        return img


# -- city skyline ---------------------------------------------------------------------------

CITY_STYLES = ("neon", "retro", "sunset", "rain")


class CitySkyline(Animation):
    """A city drifting by: two layers of buildings with lit windows that come on and off,
    blinking radio towers, traffic on the street below. Four looks (city_style): neon
    cyberpunk, a retro night with a moon and shooting stars, golden sunset, or a rainy
    night with reflections on the wet street. "any" picks one each time."""

    title = "City skyline"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        style = options.get("city_style", "any")
        self.style = style if style in CITY_STYLES else rng.choice(CITY_STYLES)
        self.neon = self.style == "neon"
        self.rain = self.style == "rain"
        if self.neon:
            self.sky = vgradient(width, height, (8, 0, 25), (70, 10, 80))
            far_col, near_col = (35, 15, 60), (10, 5, 22)
            lights = [(0, 220, 255), (255, 60, 200), (180, 120, 255), (255, 230, 120)]
        elif self.style == "sunset":
            self.sky = vgradient(width, height, (60, 30, 110), (255, 130, 50))
            far_col, near_col = (90, 45, 80), (35, 18, 35)
            lights = [(255, 210, 120), (255, 180, 80)]
        elif self.rain:
            self.sky = vgradient(width, height, (12, 14, 24), (35, 38, 50))
            far_col, near_col = (30, 32, 44), (12, 12, 18)
            lights = [(255, 200, 90), (200, 220, 255), (255, 170, 60)]
        else:
            self.sky = vgradient(width, height, (2, 4, 20), (25, 25, 60))
            far_col, near_col = (22, 24, 48), (8, 8, 18)
            lights = [(255, 200, 90), (255, 230, 160), (255, 170, 60), (200, 220, 255)]
        self.lights = lights
        self.stars = [] if self.style in ("sunset", "rain") else \
            [(rng.randrange(width), rng.randrange(height // 2), rng.uniform(0, 6)) for _ in range(width // 6)]
        self.drops = [[rng.uniform(0, width), rng.uniform(0, height), rng.uniform(40, 60)]
                      for _ in range(width // 5)] if self.rain else []
        self.moon = (round(self.core_x(rng.uniform(0.25, 0.9))), rng.randint(2, 5))
        span = max(width * 2, 400)
        self.far, self.far_windows, _ = self._layer(span, far_col, 0.25, (8, 22), dim=0.45)
        self.near, self.near_windows, self.towers = self._layer(span, near_col, 0.4, (10, 27), dim=1.0)
        self.span = span
        self.cars: list[list[float]] = []
        self.shooting: list[float] | None = None
        self.next_shot = rng.uniform(2, 6)
        self.twinkle = 0.0

    def backdrop(self):
        return self.sky

    def _layer(self, span, color, lit_share, heights, dim):
        img = Image.new("RGBA", (span, self.h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        windows, towers = [], []
        x = 0
        r = self.rng
        while x < span:
            bw, bh = r.randint(7, 18), r.randint(*heights)
            top = self.h - 1 - bh
            d.rectangle([x, top, x + bw - 1, self.h - 1], fill=color + (255,))
            roof = r.random()
            if roof < 0.2:                                      # stepped top
                d.rectangle([x + 2, top - 3, x + bw - 3, top], fill=color + (255,))
            elif roof < 0.35 and dim == 1.0:                    # a radio tower
                tx = x + bw // 2
                d.line([(tx, top - 6), (tx, top)], fill=(90, 90, 100, 255))
                towers.append((tx, top - 7))
            elif roof < 0.45:                                   # a spire
                d.polygon([(x + bw // 2 - 2, top), (x + bw // 2, top - 5), (x + bw // 2 + 2, top)],
                          fill=color + (255,))
            for wy in range(top + 2, self.h - 2, 2):
                for wx in range(x + 2, min(x + bw - 2, span), 2):     # (the last building may run off the end)
                    on = r.random() < lit_share
                    c = scale(r.choice(self.lights), dim * r.uniform(0.6, 1.0))
                    windows.append((wx, wy, c, color))
                    if on:
                        d.point((wx, wy), fill=c + (255,))
            if self.neon and dim == 1.0 and r.random() < 0.25 and bw >= 10:   # a neon sign
                sc = r.choice([(255, 40, 160), (0, 230, 255), (120, 255, 80)])
                sy = top + r.randint(3, max(3, bh // 2))
                d.rectangle([x + 2, sy, x + bw - 3, sy + 2], outline=sc + (255,))
            x += bw + r.randint(0, 3)
        return img, windows, towers

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self.twinkle += dt
        while self.twinkle > 0.15:                               # a window turns on or off
            self.twinkle -= 0.15
            for layer, windows in ((self.near, self.near_windows), (self.far, self.far_windows)):
                if windows:
                    wx, wy, c, wall = r.choice(windows)
                    lit = layer.getpixel((wx, wy))[:3] == c
                    layer.putpixel((wx, wy), (wall if lit else c) + (255,))
        if r.random() < dt * 0.8:
            right = r.random() < 0.5
            self.cars.append([-2.0 if right else self.w + 1.0, 30 if right else -30, right])
        for c in self.cars:
            c[0] += c[1] * dt
        self.cars = [c for c in self.cars if -3 <= c[0] <= self.w + 3]
        self.next_shot -= dt
        if self.next_shot <= 0 and self.shooting is None:
            self.shooting = [r.uniform(self.w * 0.2, self.w), r.uniform(0, 4), 0.0]
            self.next_shot = r.uniform(5, 12)
        if self.shooting:
            self.shooting[2] += dt
            if self.shooting[2] > 0.7 or self.style in ("sunset", "rain"):
                self.shooting = None
        for drop in self.drops:
            drop[1] += drop[2] * dt
            drop[0] -= drop[2] * 0.2 * dt
            if drop[1] > self.h:
                drop[0], drop[1] = self.rng.uniform(0, self.w + 8), -2.0

    def _scrolled(self, layer: Image.Image, speed: float) -> Image.Image:
        off = int(self.t * speed) % self.span
        out = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        piece = layer.crop((off, 0, min(self.span, off + self.w), self.h))
        out.paste(piece, (0, 0))
        if piece.width < self.w:
            out.paste(layer.crop((0, 0, self.w - piece.width, self.h)), (piece.width, 0))
        return out

    def image(self):
        img = self.sky.copy()
        d = ImageDraw.Draw(img)
        for x, y, p in self.stars:
            b = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(self.t * 2 + p))
            d.point((x, y), fill=scale((200, 200, 255), b))
        mx, my = self.moon
        if self.style == "sunset":
            d.ellipse([mx - 2, 14, mx + 10, 26], fill=(255, 200, 90))
        elif not self.rain:
            d.ellipse([mx, my, mx + 6, my + 6], fill=(240, 235, 200))
            d.ellipse([mx + 2, my - 1, mx + 8, my + 5], fill=img.getpixel((min(self.w - 1, mx + 8), my + 8)))
        if self.shooting:
            sx, sy, age = self.shooting
            hx, hy = sx - age * 60, sy + age * 20
            for k in range(7):
                d.point((round(hx + k * 1.5), round(hy - k * 0.5)), fill=scale((255, 255, 230), 1 - k / 7))
        far = self._scrolled(self.far, 4)
        img.paste(far, (0, 0), far)
        near = self._scrolled(self.near, 10)
        img.paste(near, (0, 0), near)
        blink = (self.t % 1.6) < 0.5
        off = int(self.t * 10) % self.span
        for tx, ty in self.towers:
            x = (tx - off) % self.span
            if x < self.w and blink:
                d.point((x, ty), fill=(255, 30, 30))
        d.line([(0, self.h - 1), (self.w - 1, self.h - 1)], fill=(15, 15, 20))
        for x, _, right in self.cars:
            if right:
                d.point((round(x), self.h - 1), fill=(255, 255, 220))
            else:
                d.point((round(x), self.h - 1), fill=(255, 30, 30))
        if self.rain:
            for x, y, sp in self.drops:                                # streaks of rain
                d.line([(round(x), round(y)), (round(x) + 1, round(y) - 2)], fill=(110, 120, 150))
            for x in range(0, self.w, 2):                              # the wet street shines
                c = img.getpixel((x, self.h - 4))
                if max(c) > 120 and (x + int(self.t * 10)) % 5:
                    d.point((x, self.h - 1), fill=scale(c, 0.5))
        return img


# -- train ----------------------------------------------------------------------------------

def _wheel(d: ImageDraw.ImageDraw, x: float, y: int, angle: float, color=(60, 60, 70)):
    x = round(x)
    d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=color)
    d.point((x + round(math.cos(angle) * 1.4), y + round(math.sin(angle) * 1.4)), fill=(200, 200, 210))


class Train(Animation):
    """A little steam train pulling boxcars across the countryside: holiday lights and
    presents in December, cargo the rest of the year, and your own banner car if you set
    one. Day, sunset or night sky depending on the time."""

    title = "Train"
    seconds = 20.0

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        hour = _hour()
        top, horizon = sky_colors(hour)
        self.night = is_night(hour)
        self.bg = vgradient(width, height, top, horizon)
        d = ImageDraw.Draw(self.bg)
        if self.night:
            for _ in range(width // 5):
                d.point((rng.randrange(width), rng.randrange(height // 2)), fill=(170, 170, 210))
            d.ellipse([width - 30, 2, width - 25, 7], fill=(235, 230, 200))
        elif 7.5 <= hour < 17.5:
            d.ellipse([width - 34, 2, width - 27, 9], fill=(255, 230, 120))
        k = 0.35 if self.night else 1.0
        # rolling hills, then a row of pine trees, then the track
        for x in range(width):
            hill = height - 10 - round(5 + 4 * math.sin(x / 23 + rng.random() * 0.05) + 3 * math.sin(x / 9.0))
            d.line([(x, hill), (x, height - 1)], fill=scale((40, 110, 50), k))
        for x in range(rng.randrange(6), width, rng.randint(9, 14)):
            th = rng.randint(5, 9)
            d.polygon([(x - 3, height - 5), (x, height - 5 - th), (x + 3, height - 5)],
                      fill=scale((20, 90, 40), k))
        d.rectangle([0, height - 4, width - 1, height - 1], fill=scale((70, 60, 50), k))
        for x in range(0, width, 4):
            d.line([(x, height - 2), (x + 2, height - 2)], fill=scale((110, 70, 40), k))
        d.line([(0, height - 3), (width - 1, height - 3)], fill=scale((150, 150, 160), k))
        self.cars = self._cars()
        self.length = sum(w for _, w in self.cars) + 2 * (len(self.cars) - 1)
        self.x = float(width + 4)
        self.speed = (width + self.length + 12) / ((options.get("seconds") or self.seconds) - 1.0)
        self.smoke = Particles()
        self.puff = 0.0

    def _cars(self) -> list[tuple[str, int]]:
        r = self.rng
        banner = str(self.options.get("train_text") or "").strip().upper()
        december = date.today().month == 12
        middle = (["lights", "presents", "tree", "lights"] if december else
                  r.sample(["box", "tank", "coal", "logs", "container", "box"], 4))
        cars = [("engine", 30), ("tender", 14)]
        cars += [(m, 22) for m in middle[:2]]
        if banner:
            cars.append(("banner:" + banner, FONT_5X7.text_width(banner) + 10))
        cars += [(m, 22) for m in middle[2:]]
        cars.append(("caboose", 20))
        return cars

    def step(self, dt):
        super().step(dt)
        self.x -= self.speed * dt
        self.puff -= dt
        stack_x = self.x + 6
        if self.puff <= 0 and -5 < stack_x < self.w + 5:
            self.puff = 0.12
            self.smoke.add(stack_x, self.h - 21, self.rng.uniform(4, 12) + self.speed * 0.3,
                           self.rng.uniform(-9, -5), self.rng.uniform(1.0, 1.8),
                           (130, 130, 140) if not self.night else (80, 80, 95))
        self.smoke.step(dt)

    def image(self):
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        for x, y, _, _, life, max_life, color, _ in self.smoke.items:
            rad = 1 + (1 - life / max_life) * 1.5
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=scale(color, 0.4 + 0.6 * life / max_life))
        x = self.x
        base = self.h - 4                                       # the rail the wheels sit on
        angle = -self.t * self.speed / 2.0
        for kind, w in self.cars:
            if x > self.w or x + w < 0:
                x += w + 2
                continue
            self._car(img, d, kind, x, w, base, angle)
            x += w + 2
            d.line([(round(x - 2), base - 4), (round(x - 1), base - 4)], fill=(80, 80, 80))   # coupling
        return img

    def _car(self, img, d, kind, x, w, base, angle):
        x0 = round(x)
        k = 0.7 if self.night else 1.0
        if kind == "engine":
            body, dark = scale((30, 30, 40), 1), (20, 20, 25)
            d.rectangle([x0 + 3, base - 11, x0 + 21, base - 4], fill=(60, 60, 75))          # boiler
            d.rectangle([x0 + 20, base - 16, x0 + 29, base - 4], fill=(150, 30, 30))        # cab
            d.rectangle([x0 + 22, base - 14, x0 + 26, base - 11], fill=(255, 220, 120) if self.night else (150, 210, 255))
            d.rectangle([x0 + 19, base - 17, x0 + 30, base - 16], fill=dark)                # roof
            d.rectangle([x0 + 5, base - 17, x0 + 8, base - 11], fill=(40, 40, 50))          # smokestack
            d.rectangle([x0 + 4, base - 18, x0 + 9, base - 17], fill=(40, 40, 50))
            d.rectangle([x0 + 12, base - 14, x0 + 15, base - 11], fill=(200, 160, 40))      # dome
            d.polygon([(x0, base - 2), (x0 + 3, base - 6), (x0 + 3, base - 2)], fill=(170, 30, 30))   # cowcatcher
            d.rectangle([x0 + 1, base - 10, x0 + 2, base - 8], fill=(255, 240, 150))        # headlight
            if self.night:
                d.polygon([(x0, base - 9), (x0 - 25, base - 14), (x0 - 25, base - 3)], fill=(40, 40, 30))
                d.rectangle([x0 + 1, base - 10, x0 + 2, base - 8], fill=(255, 250, 200))
            for wx in (x0 + 6, x0 + 12, x0 + 18, x0 + 25):
                _wheel(d, wx, base - 2, angle)
            d.line([(x0 + 6, base - 2), (x0 + 18, base - 2)], fill=(170, 170, 180))
            return
        if kind == "tender":
            d.rectangle([x0, base - 10, x0 + w - 1, base - 4], fill=(60, 60, 75))
            d.rectangle([x0 + 1, base - 11, x0 + w - 2, base - 10], fill=(25, 25, 25))
            for wx in (x0 + 3, x0 + w - 4):
                _wheel(d, wx, base - 2, angle)
            return
        if kind == "caboose":
            d.rectangle([x0, base - 11, x0 + w - 1, base - 4], fill=(190, 40, 40))
            d.rectangle([x0 + 6, base - 15, x0 + 13, base - 11], fill=(190, 40, 40))
            d.rectangle([x0 + 8, base - 14, x0 + 11, base - 12], fill=(255, 220, 120))
            d.rectangle([x0 + 3, base - 9, x0 + 5, base - 7], fill=(255, 220, 120))
            d.rectangle([x0 + w - 6, base - 9, x0 + w - 4, base - 7], fill=(255, 220, 120))
            if (self.t % 1.0) < 0.5:
                d.point((x0 + w - 1, base - 12), fill=(255, 40, 40))
            for wx in (x0 + 3, x0 + w - 4):
                _wheel(d, wx, base - 2, angle)
            return
        # a car on two wheel sets
        floor = base - 4
        for wx in (x0 + 3, x0 + w - 4):
            _wheel(d, wx, base - 2, angle)
        d.rectangle([x0, floor - 1, x0 + w - 1, floor], fill=(50, 45, 45))
        r = self.rng
        if kind.startswith("banner:"):
            words = kind.split(":", 1)[1]
            d.rectangle([x0 + 1, floor - 11, x0 + w - 2, floor - 2], fill=(20, 60, 160))
            d.rectangle([x0 + 1, floor - 11, x0 + w - 2, floor - 2], outline=(255, 255, 255))
            text(d, words, x0 + 5, floor - 9, (255, 255, 255), FONT_5X7)
        elif kind == "lights":
            d.rectangle([x0 + 1, floor - 9, x0 + w - 2, floor - 2], fill=(30, 110, 50))
            colors = [(255, 40, 40), (40, 255, 80), (60, 120, 255), (255, 220, 40)]
            for n, lx in enumerate(range(x0 + 2, x0 + w - 2, 3)):
                c = colors[(n + int(self.t * 3)) % len(colors)]
                d.point((lx, floor - 10 + (n % 2)), fill=c)
            d.ellipse([x0 + w // 2 - 3, floor - 8, x0 + w // 2 + 3, floor - 3], outline=(20, 200, 60))
            d.point((x0 + w // 2, floor - 3), fill=(255, 40, 40))
        elif kind == "presents":
            for bx, bw, bh, c in ((x0 + 2, 6, 6, (220, 40, 40)), (x0 + 9, 5, 8, (40, 120, 255)),
                                  (x0 + 15, 5, 5, (240, 200, 40))):
                d.rectangle([bx, floor - 1 - bh, bx + bw - 1, floor - 2], fill=c)
                d.line([(bx + bw // 2, floor - 1 - bh), (bx + bw // 2, floor - 2)], fill=(255, 255, 255))
        elif kind == "tree":
            cx = x0 + w // 2
            d.polygon([(cx - 7, floor - 2), (cx, floor - 15), (cx + 7, floor - 2)], fill=(20, 140, 50))
            d.point((cx, floor - 16), fill=(255, 230, 60))
            for n in range(6):
                c = [(255, 40, 40), (255, 230, 60), (60, 160, 255)][(n + int(self.t * 2)) % 3]
                d.point((cx - 4 + (n * 3) % 9, floor - 4 - (n * 5) % 9), fill=c)
        elif kind == "tank":
            d.rounded_rectangle([x0 + 1, floor - 9, x0 + w - 2, floor - 2], 3, fill=scale((200, 200, 210), k))
            d.rectangle([x0 + w // 2 - 1, floor - 11, x0 + w // 2 + 1, floor - 9], fill=(150, 150, 160))
        elif kind == "coal":
            d.polygon([(x0 + 1, floor - 8), (x0 + w - 2, floor - 8), (x0 + w - 5, floor - 2), (x0 + 4, floor - 2)],
                      fill=(110, 60, 30))
            d.pieslice([x0 + 2, floor - 12, x0 + w - 3, floor - 4], 180, 360, fill=(45, 45, 50))
        elif kind == "logs":
            for ly in (floor - 4, floor - 7):
                d.rectangle([x0 + 1, ly, x0 + w - 2, ly + 2], fill=(130, 80, 40))
                d.point((x0 + 1, ly + 1), fill=(200, 150, 90))
                d.point((x0 + w - 2, ly + 1), fill=(200, 150, 90))
        elif kind == "container":
            c = [(40, 120, 200), (220, 120, 30), (60, 160, 80), (200, 50, 50)][int(x0 // 7) % 4]
            d.rectangle([x0 + 1, floor - 10, x0 + w - 2, floor - 2], fill=scale(c, k))
            for lx in range(x0 + 3, x0 + w - 2, 3):
                d.line([(lx, floor - 9), (lx, floor - 3)], fill=scale(c, 0.6 * k))
        else:  # boxcar
            c = [(150, 60, 40), (60, 90, 150), (170, 140, 50), (90, 120, 70)][int(x0 // 5) % 4]
            d.rectangle([x0 + 1, floor - 11, x0 + w - 2, floor - 2], fill=scale(c, k))
            d.rectangle([x0 + w // 2 - 3, floor - 9, x0 + w // 2 + 3, floor - 2], outline=scale(c, 0.6 * k))
