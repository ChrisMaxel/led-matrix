"""Pixel-art scenes that follow the weather at home (see sky.py): a farm, a lake cabin, a
garden, a campfire and a road trip. Rain, snow, fog and thunderstorms; clouds drifting with
the wind; the sun, or the moon in its real phase; the season's colors; day and night.

Like the other scenes, each is drawn from pictures made once when it starts (the land, the
buildings, the trees), with small moving things on top, so it's quick even on a Pi 3.
"""

from __future__ import annotations

import math
from datetime import date

from PIL import Image, ImageChops, ImageDraw

from ...fonts import FONT_3X5
from . import sky as skies
from .scapes import Scape, layer, ridge, scrolled
from .sprites import Particles, mix, paste, scale, sprite, text_image, vgradient

CLEAR_SKY = {"night": ((2, 3, 16), (14, 18, 48)), "dawn": ((40, 40, 110), (235, 135, 80)),
             "day": ((25, 80, 190), (120, 180, 250)), "dusk": ((45, 22, 90), (250, 115, 50))}
GRAY_SKY = {"night": ((10, 10, 16), (24, 24, 32)), "dawn": ((60, 58, 75), (125, 108, 104)),
            "day": ((85, 90, 105), (140, 145, 155)), "dusk": ((55, 50, 70), (118, 94, 90))}
LIGHT = {"night": 0.42, "dawn": 0.72, "day": 1.0, "dusk": 0.68}
CLOUD = {"night": (36, 38, 50), "dawn": (205, 150, 150), "day": (228, 232, 240), "dusk": (215, 130, 115)}
WINDOW_LIT = (255, 200, 100)
SNOW = (215, 220, 235)


def A(c) -> tuple:
    """A color for drawing on a see-through picture."""
    return tuple(c) + (255,)


def moon(img: Image.Image, x: float, y: float, phase: float, r: int = 3) -> None:
    """The moon in its phase: a crescent, a half, full..."""
    lit = 1 - abs(phase - 0.5) * 2                 # 0 new .. 1 full
    if lit < 0.06:
        return
    bg = img.getpixel((max(0, min(img.width - 1, round(x))), max(0, min(img.height - 1, round(y)))))
    d = ImageDraw.Draw(img)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(235, 232, 205))
    if lit < 0.95:
        dx = (2 * r + 2) * lit * (-1 if phase < 0.5 else 1)   # the shadow: lit on the right while it grows
        d.ellipse([x - r + dx, y - r, x + r + dx, y + r], fill=bg)


def leafy_tree(rng, h: int, leaves: list, trunk, snow=None) -> Image.Image:
    """A round-topped tree h tall; no leaves = bare branches (snow on them, maybe)."""
    w = max(7, h * 2 // 3) | 1
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w // 2
    d.line([(cx, h - 1), (cx, h // 3)], fill=A(trunk))
    if leaves:
        top = h * 2 // 3
        for _ in range(4):
            rx, ry = rng.uniform(w * 0.25, w * 0.5), rng.uniform(top * 0.25, top * 0.42)
            px, py = cx + rng.uniform(-w * 0.18, w * 0.18), rng.uniform(ry, max(ry, top - ry))
            d.ellipse([px - rx, py - ry, px + rx, py + ry], fill=A(leaves[0]))
        for _ in range(w * h // 5):                    # the canopy's other colors
            x, y = rng.randrange(w), rng.randrange(top)
            if img.getpixel((x, y))[3]:
                d.point((x, y), fill=A(rng.choice(leaves)))
    else:
        for k in range(3):
            y = h // 3 + k * max(1, h // 6)
            side = 1 if k % 2 else -1
            end = (cx + side * rng.randint(2, cx), y - rng.randint(2, 3))
            d.line([(cx, y), end], fill=A(trunk))
            if snow:
                d.point(end, fill=A(snow))
        if snow:
            d.point((cx, h // 3 - 1), fill=A(snow))
    return img


def pine_tree(h: int, color, snow=None, trunk=(40, 28, 20)) -> Image.Image:
    w = max(5, (h * 2 // 3) | 1)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w // 2
    d.line([(cx, h - 1), (cx, h - 2)], fill=A(trunk))
    tiers = max(2, h // 4)
    for k in range(tiers):                             # stacked triangles, wider lower down
        top = round(k * (h - 3) / (tiers + 1))
        bottom = min(h - 2, top + (h - 2) // tiers + 2)
        half = max(1, round((k + 1) / tiers * cx))
        d.polygon([(cx - half, bottom), (cx, top), (cx + half, bottom)], fill=A(color))
        if snow:
            d.line([(cx - half, bottom), (cx - half + 1, bottom)], fill=A(snow))
            d.line([(cx + half - 1, bottom), (cx + half, bottom)], fill=A(snow))
    if snow:
        d.point((cx, 0), fill=A(snow))
    return img


class Outdoor(Scape):
    """A scene under the real sky: works out the sky's colors, the sun or moon, clouds,
    rain, snow, fog and lightning; the scene draws its land and things in between."""

    horizon = 20           # where the land starts
    rush = 0.0             # extra sideways speed for rain and snow (the road trip drives into it)
    geese = False          # a V of geese now and then in spring and fall

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self._trees: dict[tuple, list[Image.Image]] = {}
        self._pines: dict[tuple, Image.Image] = {}
        wx = self.wx = options.get("sky") or skies.current()
        self.gray = 1.0 if wx.kind != "clear" else max(0.0, min(1.0, (wx.clouds - 0.45) / 0.45))
        (t1, b1), (t2, b2) = CLEAR_SKY[wx.phase], GRAY_SKY[wx.phase]
        top, bottom = mix(t1, t2, self.gray), mix(b1, b2, self.gray)
        if wx.kind == "storm":
            top, bottom = scale(top, 0.6), scale(bottom, 0.7)
        elif wx.kind == "fog":
            bottom = mix(bottom, (45, 45, 52) if wx.night else (160, 160, 165), 0.6)
        elif wx.kind == "snow" and not wx.night:
            top, bottom = mix(top, (150, 155, 170), 0.3), mix(bottom, (190, 195, 205), 0.3)
        if wx.hot and wx.phase == "day" and self.gray < 0.5:
            bottom = mix(bottom, (215, 205, 160), 0.35)              # a hazy, hot horizon
        self.sky_top, self.sky_bottom = top, bottom
        self.sky = vgradient(width, height, top, bottom)
        self.light = LIGHT[wx.phase] * (1 - 0.25 * self.gray)
        if wx.night and self.gray < 0.75:
            self.add_stars(round(width / 5 * (1 - self.gray)), max(4, self.horizon - 3))
        self.wind = max(-25.0, min(25.0, wx.drift))
        self.windy = min(1.0, wx.wind / 25)
        self.december = date.today().month == 12
        self._sun_and_moon()
        self._make_clouds()
        self._make_weather()
        self.fireflies: list[list[float]] = []
        self.flock: list[float] | None = None
        self.next_flock = rng.uniform(4, 12)

    # -- colors ------------------------------------------------------------------------------

    def lit(self, c, k: float = 1.0):
        """A color as it looks in this light: bluish at night, warm at sunrise and sunset."""
        ph = self.wx.phase
        if ph == "night":
            c = mix(c, (30, 40, 95), 0.3)
        elif ph in ("dawn", "dusk"):
            c = mix(c, (255, 130, 70), 0.18)
        return scale(c, self.light * k)

    def snow_color(self):
        return self.lit(SNOW, 1.7 if self.wx.night else 1.0)        # snow shines under the moon

    def ground_color(self):
        wx = self.wx
        if wx.snowy_ground:
            return SNOW
        return {"spring": (60, 140, 45), "summer": (120, 125, 45) if wx.hot else (60, 125, 35),
                "fall": (115, 100, 40), "winter": (90, 85, 58)}[wx.season]

    def grass(self):
        return self.snow_color() if self.wx.snowy_ground else self.lit(self.ground_color())

    def leaf_colors(self) -> list:
        return [self.lit(c) for c in {
            "spring": [(70, 160, 60), (90, 180, 70), (255, 170, 200)],
            "summer": [(30, 105, 35), (45, 125, 40), (25, 90, 30)],
            "fall": [(210, 90, 20), (230, 160, 30), (170, 50, 20), (190, 120, 30)],
            "winter": []}[self.wx.season]]

    def tree(self, h: int, haze: float = 0.0):
        """A tree for the season (bare in winter); haze fades it toward the sky (far away).
        A few of each size are drawn and then reused, so a scene full of trees is quick to make."""
        pool = self._trees.setdefault((h, haze), [])
        if len(pool) >= 3:
            return self.rng.choice(pool)
        snow = self.snow_color() if self.wx.snowy_ground else None
        far = lambda c: mix(c, self.sky_bottom, haze)                           # noqa: E731
        pool.append(leafy_tree(self.rng, h, [far(c) for c in self.leaf_colors()], far(self.lit((70, 48, 30))),
                               far(snow) if snow else None))
        return pool[-1]

    def pine(self, h: int, k: float = 1.0, haze: float = 0.0):
        if (h, k, haze) not in self._pines:
            snow = self.snow_color() if self.wx.snowy_ground else None
            far = lambda c: mix(c, self.sky_bottom, haze)                       # noqa: E731
            self._pines[(h, k, haze)] = pine_tree(h, far(self.lit((22, 75, 40), k)), far(snow) if snow else None,
                                                  far(self.lit((50, 34, 22), k)))
        return self._pines[(h, k, haze)]

    def window_color(self):
        return WINDOW_LIT if self.wx.phase in ("night", "dusk") else self.lit((70, 95, 130))

    # -- the sky -----------------------------------------------------------------------------

    def _sky_at(self, x: float, y: float):
        return self.sky.getpixel((max(0, min(self.w - 1, round(x))), max(0, min(self.h - 1, round(y)))))

    def sun_spot(self) -> tuple[float, float]:
        """Where the sun (or at night the moon) is."""
        wx = self.wx
        if wx.phase == "day":
            return (self.core_x(0.12 + 0.76 * wx.sun),
                    self.horizon - 5 - math.sin(math.pi * wx.sun) * max(2, self.horizon - 10))
        if wx.phase == "dawn":
            return self.core_x(0.18), self.horizon - 2
        if wx.phase == "dusk":
            return self.core_x(0.8), self.horizon - 2
        return self.core_x(0.2 + 0.6 * wx.sun), 4 + (1 - math.sin(math.pi * wx.sun)) * 4

    def _sun_and_moon(self):
        wx, d = self.wx, ImageDraw.Draw(self.sky)
        x, y = self.sun_spot()
        self.sun_xy = (x, y)
        self.sun_shown = self.gray < 0.8 and wx.kind != "fog"
        if wx.night:
            self.stars = [s for s in self.stars if (s[0] - x) ** 2 + (s[1] - y) ** 2 > 30]
            if self.sun_shown:
                moon(self.sky, x, y, wx.moon)
            return
        if not self.sun_shown:
            if wx.phase == "day":                       # a brighter patch behind the clouds
                d.ellipse([x - 6, y - 4, x + 6, y + 4], fill=mix(self._sky_at(x, y), (255, 255, 240), 0.15))
            return
        if wx.phase == "day":
            r = 4 if wx.hot else 3
            if wx.hot:
                d.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=mix(self._sky_at(x, y), (255, 240, 160), 0.45))
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 242, 160) if wx.hot else (255, 230, 110))
        else:
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 175, 70) if wx.phase == "dusk" else (255, 190, 100))

    def _make_clouds(self):
        wx, r = self.wx, self.rng
        cover = 0.25 if wx.kind == "fog" else wx.clouds
        c = CLOUD[wx.phase]
        if self.gray > 0.4:
            c = mix(c, mix(self.sky_top, (255, 255, 255), 0.08 if wx.night else 0.3), 0.6)
        if wx.kind == "storm":
            c = scale(c, 0.6)
        shade = scale(c, 0.8)
        self.clouds: list[list] = []
        lowest = max(1, self.horizon - 9)
        for _ in range(round(self.w / 40 * cover)):
            cw, ch = r.randint(14, 30), r.randint(5, 8)
            img = Image.new("RGBA", (cw, ch + 1), (0, 0, 0, 0))
            cd = ImageDraw.Draw(img)
            puffs = []
            for _ in range(r.randint(3, 5)):
                pw = r.uniform(7, 14)
                px, py = r.uniform(0, cw - pw), r.uniform(0, ch - 4)
                puffs.append((px, py, px + pw, ch - 1))
            for a, b, e, f in puffs:                      # a darker underside...
                cd.ellipse([a, b + 1, e, f + 1], fill=A(shade))
            for p in puffs:                               # ...under the puffs
                cd.ellipse(p, fill=A(c))
            self.clouds.append([img, r.uniform(-cw, self.w), r.uniform(0, lowest), r.uniform(0.7, 1.3)])
        self.cloud_speed = self.wind * 0.4 if abs(self.wind) > 1 else 1.2

    def _make_weather(self):
        wx, r, w, h = self.wx, self.rng, self.w, self.h
        self.rain: list[list[float]] = []
        self.snow: list[list[float]] = []
        if wx.wet:
            self.rain = [[r.uniform(0, w), r.uniform(0, h), r.uniform(48, 70)]
                         for _ in range(int(w * (0.1 + 0.28 * wx.amount)))]
        if wx.kind == "snow":
            self.snow = [[r.uniform(0, w), r.uniform(0, h), r.uniform(5, 11), r.uniform(0, 6)]
                         for _ in range(int(w * (0.08 + 0.22 * wx.amount)))]
        self.rain_c = mix(self.sky_bottom, (190, 205, 240), 0.5)
        self.flake_c = (235, 240, 255) if not wx.night else (150, 155, 178)
        self.flash, self.bolt = 0.0, []
        self.next_flash = r.uniform(2, 6)
        self.fog = self._fog() if wx.kind == "fog" else None

    def _fog(self) -> Image.Image:
        """Banks of fog, thicker low down: a see-through layer that drifts by."""
        span, h = self.span, self.h
        thick = ridge(span, 0.55, 0.45, self.rng, 4)
        row = bytes(max(0, min(255, round(255 * (0.3 + 0.45 * v)))) for v in thick)
        across = Image.frombytes("L", (span, 1), row).resize((span, h))
        down = Image.new("L", (1, h))
        down.putdata([round(255 * (0.45 + 0.55 * y / (h - 1))) for y in range(h)])
        alpha = ImageChops.multiply(across, down.resize((span, h)))
        fog = Image.new("RGBA", (span, h), A((48, 48, 56) if self.wx.night else (168, 168, 174)))
        fog.putalpha(alpha)
        return fog

    def add_fireflies(self, n: int, top: float, bottom: float) -> None:
        if self.wx.warm_night:
            self.fireflies = [[self.rng.uniform(0, self.w), self.rng.uniform(top, bottom), self.rng.uniform(0, 6)]
                              for _ in range(n)]

    # -- moving --------------------------------------------------------------------------------

    def step(self, dt):
        super().step(dt)
        w, h, r = self.w, self.h, self.rng
        for c in self.clouds:
            c[1] += self.cloud_speed * c[3] * dt
            cw = c[0].width
            if c[1] > w + 2:
                c[1] = -cw - 2.0
            elif c[1] < -cw - 2:
                c[1] = w + 2.0
        side = self.wind * 0.5 + self.rush
        for p in self.rain:
            p[1] += p[2] * dt
            p[0] = (p[0] + side * dt) % (w + 20)
            if p[1] > h + 3:
                p[1] -= h + 6
                p[0] = r.uniform(0, w + 20)
        for f in self.snow:
            f[1] += f[2] * dt
            f[0] = (f[0] + (math.sin(self.t * 1.4 + f[3]) * 3 + self.wind * 0.4 + self.rush) * dt) % (w + 4)
            if f[1] > h:
                f[0], f[1] = r.uniform(0, w), -1.0
        for ff in self.fireflies:
            ff[0] += math.sin(self.t * 0.9 + ff[2]) * 3 * dt
            ff[1] += math.cos(self.t * 0.7 + ff[2] * 2) * 2 * dt
        if self.wx.kind == "storm":
            self.flash = max(0.0, self.flash - dt)
            self.next_flash -= dt
            if self.next_flash <= 0:
                self.next_flash, self.flash = r.uniform(3, 9), 0.3
                x, y = self.core_x(r.uniform(0.1, 0.9)), 0
                self.bolt = [(x, 0)]
                while y < self.horizon:
                    y, x = y + r.randint(2, 4), x + r.randint(-3, 3)
                    self.bolt.append((x, min(y, self.horizon)))
        if self.geese and self.wx.season in ("spring", "fall") and not self.wx.night and not self.wx.wet:
            self.next_flock -= dt
            if self.flock is None and self.next_flock <= 0:
                right = r.random() < 0.5
                self.flock = [-30.0 if right else w + 30.0, r.uniform(3, max(4, self.horizon - 10)),
                              14.0 if right else -14.0]
            if self.flock:
                self.flock[0] += self.flock[2] * dt
                if not -40 <= self.flock[0] <= w + 40:
                    self.flock, self.next_flock = None, r.uniform(15, 35)

    # -- drawing ---------------------------------------------------------------------------------

    def sky_image(self) -> Image.Image:
        """The sky, stars and clouds: the scene draws its land on top."""
        img = self.base_image()
        for cimg, x, y, _ in self.clouds:
            img.paste(cimg, (round(x), round(y)), cimg)
        if self.flock:
            d = ImageDraw.Draw(img)
            x0, y0, v = self.flock
            back = -1 if v > 0 else 1
            for k in range(7):                                # a V of geese
                bx, by = x0 + back * abs(k - 3) * 3, y0 + abs(k - 3) * 1.5
                flap = 1 if math.sin(self.t * 7 + k) > 0 else 0
                c = self.lit((40, 40, 45), 0.8)
                d.point((round(bx), round(by)), fill=c)
                d.point((round(bx) + back, round(by) - flap), fill=c)
        return img

    def finish(self, img: Image.Image) -> Image.Image:
        """Rain, snow, fireflies, fog and lightning on top of everything."""
        d = ImageDraw.Draw(img)
        if self.rain:
            dx = max(-2, min(2, round((self.wind * 0.5 + self.rush) / 20)))
            for x, y, _ in self.rain:
                d.line([(round(x), round(y)), (round(x) - dx, round(y) - 2)], fill=self.rain_c)
        for x, y, _, _ in self.snow:
            d.point((round(x), round(y)), fill=self.flake_c)
        for x, y, p in self.fireflies:
            b = math.sin(self.t * 2.3 + p * 3)
            if b > 0.35:
                d.point((round(x), round(y)), fill=scale((200, 255, 90), b))
        if self.fog is not None:
            part = scrolled(self.fog, self.t * 3, self.w)
            img.paste(part, (0, 0), part)
        if self.flash > 0 and (self.flash > 0.2 or 0.05 < self.flash < 0.1):     # a double flicker
            img = Image.blend(img, Image.new("RGB", img.size, (210, 210, 230)), 0.3)
            ImageDraw.Draw(img).line(self.bolt, fill=(255, 255, 230))
        return img


def _occupied(spans, x: float, pad: float = 0) -> bool:
    return any(a - pad <= x <= b + pad for a, b in spans)


# -- farm --------------------------------------------------------------------------------------

class Farm(Outdoor):
    """A farm under the real sky: a red barn and silo, the farmhouse, a windmill that turns
    with the wind, cows out in good weather, a tractor in the fields in summer and fall,
    smoke from the chimney when it's cold, lit windows after dark."""

    title = "Farm"
    horizon = 19
    geese = True

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        land = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(land)
        grass = self.grass()
        far = mix(grass, self.sky_bottom, 0.45)
        hills = ridge(w, 18.5, 2.0, r, 3)
        for x, top in enumerate(hills):
            d.line([(x, round(top)), (x, h - 1)], fill=A(far))
        dark = scale(far, 0.75)
        for x in range(w):                                     # woods along the far hills
            if math.sin(x * 0.05) + math.sin(x * 0.13 + 1) > 0.9:
                d.line([(x, round(hills[x]) - r.randint(1, 3)), (x, round(hills[x]))], fill=A(dark))
        d.rectangle([0, 21, w, h - 1], fill=A(grass))
        self._fields(d)
        bx, hx = round(self.core_x(0.12)), round(self.core_x(0.55))
        self.mill_x = round(self.core_x(0.86))
        spans = [(bx - 3, bx + 30), (hx - 3, hx + 18), (self.mill_x - 5, self.mill_x + 9)]
        x = r.randrange(4, 12)
        while x < w:                                           # trees wherever there's room
            if not _occupied(spans, x, 4):
                t = self.tree(r.randint(7, 11))
                land.paste(t, (x - t.width // 2, 22 - t.height), t)
            x += r.randint(8, 22)
        post = self.lit((120, 95, 70))
        for x in range(r.randrange(5), w, 6):                  # the fence
            d.line([(x, 20), (x, 23)], fill=A(post))
            if wx.snowy_ground:
                d.point((x, 20), fill=A(self.snow_color()))
        d.line([(0, 21), (w, 21)], fill=A(post))
        self.lights: list[tuple[int, int]] = []
        self._barn(d, bx, 23)
        self._silo(d, bx + 21, 23)
        self._house(d, hx, 23)
        self._mill_tower(d, self.mill_x)
        self.land = land
        self.blades = r.uniform(0, math.tau)
        self.smoke = Particles()
        self.puff = 0.0
        self.chimney = (hx + 11, 10)
        cows_out = not wx.night and wx.kind in ("clear", "cloudy") and not wx.snowy_ground
        cow = sprite(["wkwwkw..", "wwwkwwwk", "kwwwwwkk", ".k.k.k.."],
                     {"w": self.lit((225, 225, 220)), "k": self.lit((30, 30, 30))})
        self.cow_imgs = (cow, cow.transpose(Image.FLIP_LEFT_RIGHT))
        self.cows: list[list[float]] = []
        if cows_out:
            for _ in range(max(3, w // 60)):
                cx = r.uniform(0, w)
                if not _occupied(spans, cx, 6):
                    self.cows.append([cx, r.choice((-1.0, 1.0)), r.uniform(0, 5)])
        self.tractor = (self.core_x(-0.1) if wx.season in ("summer", "fall") and wx.phase == "day"
                        and wx.kind in ("clear", "cloudy") and not wx.snowy_ground else None)
        self.dust = Particles()
        self.add_fireflies(w // 22, 17, 24)

    def _fields(self, d):
        wx, w, h, r = self.wx, self.w, self.h, self.rng
        if wx.snowy_ground:
            d.rectangle([0, 24, w, h - 1], fill=A(self.snow_color()))
            stub = mix(self.snow_color(), self.lit((130, 110, 75)), 0.5)
            for y in (26, 30):
                for x in range(r.randrange(5), w, 5):
                    if r.random() < 0.6:
                        d.point((x, y), fill=A(stub))
            return
        soil = self.lit((80, 52, 30))
        crop = self.lit({"spring": (90, 170, 60), "summer": (170, 150, 60) if wx.hot else (70, 140, 35),
                         "fall": (205, 165, 60), "winter": (120, 100, 70)}[wx.season])
        d.rectangle([0, 24, w, h - 1], fill=A(soil))
        y, thick = 24, 1
        while y < h:                                           # rows of crops, wider nearer
            if wx.season == "spring":
                for x in range(r.randrange(2), w, 2):
                    d.line([(x, y), (x, min(h - 1, y + thick - 1))], fill=A(crop))
            else:
                d.rectangle([0, y, w, min(h - 1, y + thick - 1)], fill=A(crop))
            y, thick = y + thick + 1, thick + 1
        if wx.season == "fall":                                # round hay bales
            bale = self.lit((185, 145, 70))
            for x in range(r.randrange(20), w, r.randint(28, 44)):
                d.ellipse([x, 26, x + 3, 29], fill=A(bale), outline=A(scale(bale, 0.75)))

    def _barn(self, d, x, base):
        wx = self.wx
        red, trim = self.lit((150, 30, 25)), self.lit((225, 220, 210))
        top = base - 8
        roof = [(x - 1, top), (x + 2, top - 4), (x + 8, top - 6), (x + 14, top - 4), (x + 17, top)]
        d.rectangle([x, top, x + 16, base], fill=A(red))
        d.polygon(roof, fill=A(red))
        d.line(roof, fill=A(self.snow_color() if wx.snowy_ground else self.lit((60, 50, 50))))
        d.rectangle([x + 5, base - 5, x + 11, base], outline=A(trim))
        d.line([(x + 5, base - 5), (x + 11, base)], fill=A(trim))
        d.line([(x + 5, base), (x + 11, base - 5)], fill=A(trim))
        d.rectangle([x + 7, top - 3, x + 9, top - 1], fill=A(self.window_color() if wx.night else self.lit((40, 20, 15))))
        if wx.phase in ("night", "dusk"):
            d.point((x + 8, base - 7), fill=A((255, 230, 150)))         # the light over the door
        if self.december:
            d.ellipse([x + 7, top - 3, x + 9, top - 1], outline=A(self.lit((30, 120, 40), 1.4)))

    def _silo(self, d, x, base):
        body, band = self.lit((130, 135, 145)), self.lit((95, 100, 110))
        d.rectangle([x, 9, x + 5, base], fill=A(body))
        for y in range(12, base, 4):
            d.line([(x, y), (x + 5, y)], fill=A(band))
        d.ellipse([x, 6, x + 5, 12], fill=A(self.snow_color() if self.wx.snowy_ground else self.lit((150, 155, 165))))

    def _house(self, d, x, base):
        wx = self.wx
        wall, roof = self.lit((225, 222, 210)), self.lit((90, 45, 40))
        top = base - 7
        d.rectangle([x, top, x + 14, base], fill=A(wall))
        d.polygon([(x - 2, top), (x + 7, top - 5), (x + 16, top)], fill=A(self.snow_color() if wx.snowy_ground else roof))
        d.rectangle([x + 10, top - 6, x + 11, top - 3], fill=A(self.lit((110, 60, 50))))
        win = self.window_color()
        for wx_ in (x + 2, x + 10):
            d.rectangle([wx_, top + 2, wx_ + 2, top + 4], fill=A(win))
        d.rectangle([x + 6, top + 3, x + 8, base], fill=A(self.lit((90, 60, 40))))
        d.line([(x - 1, base - 3), (x + 15, base - 3)], fill=A(self.lit((180, 175, 165))))   # the porch rail
        if self.december:
            self.lights = [(round(x - 2 + k * 9 / 4.5), round(top - k * 5 / 4.5)) for k in range(5)] + \
                          [(round(x + 7 + k * 9 / 4.5), round(top - 5 + k * 5 / 4.5)) for k in range(1, 5)]
        if wx.season == "fall":
            for k in range(3):
                d.ellipse([x + 15 + k * 3, base - 1, x + 17 + k * 3, base + 1], fill=A(self.lit((230, 110, 20))))

    def _mill_tower(self, d, x):
        steel = self.lit((150, 150, 155))
        d.line([(x - 3, 22), (x, 7)], fill=A(steel))
        d.line([(x + 3, 22), (x, 7)], fill=A(steel))
        for y in (11, 15, 19):
            half = round((y - 7) / 15 * 3)
            d.line([(x - half, y), (x + half, y)], fill=A(steel))

    def step(self, dt):
        super().step(dt)
        self.blades += (0.6 + 7 * self.windy) * dt
        if self.wx.temp < 50:
            self.puff -= dt
            if self.puff <= 0:
                self.puff = 0.3
                x, y = self.chimney
                self.smoke.add(x + 0.5, y, self.wind * 0.3 + self.rng.uniform(-1, 1), self.rng.uniform(-5, -3), 2.6,
                               self.lit((150, 150, 160), 1.2))
        self.smoke.step(dt)
        for c in self.cows:
            c[2] -= dt
            if c[2] <= 0:
                c[2] = self.rng.uniform(2, 6)
                if self.rng.random() < 0.3:
                    c[1] = -c[1]
            elif c[2] < 1.5:
                c[0] += c[1] * 1.5 * dt
        if self.tractor is not None:
            self.tractor += 5 * dt
            if self.tractor > self.w + 10:
                self.tractor = -12.0
            if self.rng.random() < dt * 8:
                self.dust.add(self.tractor, 28, self.rng.uniform(-4, -1), self.rng.uniform(-3, -1), 1.0,
                              self.lit((150, 120, 80)))
        self.dust.step(dt)

    def image(self):
        img = self.sky_image()
        img.paste(self.land, (0, 0), self.land)
        d = ImageDraw.Draw(img)
        mx, my = self.mill_x, 6
        steel = self.lit((185, 185, 190))
        for k in range(8):                                     # the windmill's wheel
            a = self.blades + k * math.tau / 8
            d.line([(mx, my), (round(mx + math.cos(a) * 4), round(my + math.sin(a) * 4))], fill=steel)
        d.line([(mx, my), (mx + 6, my)], fill=steel)
        d.line([(mx + 6, my - 1), (mx + 6, my + 1)], fill=steel)
        for x, facing, _ in self.cows:
            paste(img, self.cow_imgs[0 if facing > 0 else 1], x - 4, 17)
        if self.tractor is not None:
            self._tractor(d, self.tractor, 30)
        self.dust.draw(d)
        self.smoke.draw(d)
        if self.lights:
            colors = [(255, 40, 40), (40, 255, 60), (60, 120, 255), (255, 200, 40)]
            for k, (x, y) in enumerate(self.lights):
                if (k + int(self.t * 2)) % 4:
                    d.point((x, y), fill=colors[(k + int(self.t)) % 4])
        return self.finish(img)

    def _tractor(self, d, x, base):
        x = round(x)
        body, cab = self.lit((190, 40, 30)), self.lit((60, 60, 65))
        d.rectangle([x, base - 4, x + 7, base - 2], fill=body)
        d.rectangle([x + 1, base - 7, x + 3, base - 5], outline=cab)
        d.line([(x + 6, base - 7), (x + 6, base - 5)], fill=cab)                 # the exhaust
        d.ellipse([x - 1, base - 3, x + 3, base + 1], fill=(20, 20, 20), outline=cab)
        d.ellipse([x + 6, base - 2, x + 8, base], fill=(20, 20, 20))


# -- lake cabin --------------------------------------------------------------------------------

class Lake(Outdoor):
    """A cabin on a lake under the real sky: the far shore's trees mirrored in the water,
    the sun's or moon's path across it, a canoe and a loon on summer days, rings from
    raindrops, and in a cold winter the lake frozen over, with an ice-fishing shack and a
    skater. Smoke from the cabin's chimney when it's cool; fireflies on summer nights."""

    title = "Lake cabin"
    horizon = 15
    geese = True

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        self.top = self.horizon + 1                                    # the water starts here
        far = Image.new("RGBA", (w, self.top), (0, 0, 0, 0))
        haze = 0.35 if not wx.kind == "fog" else 0.6
        leafy = bool(self.leaf_colors())
        x = 0
        while x < w:                                                   # the far shore's woods
            hgt = r.randint(4, 7)
            t = self.tree(hgt, haze) if leafy and r.random() < 0.35 else self.pine(hgt, 0.85, haze)
            far.paste(t, (x - t.width // 2, self.top - t.height), t)
            x += r.randint(2, 4)
        ImageDraw.Draw(far).line([(0, self.top - 1), (w, self.top - 1)],
                                 fill=A(self.snow_color() if wx.snowy_ground else mix(self.lit((40, 60, 35)), self.sky_bottom, haze)))
        self.far = far
        refl = far.transpose(Image.FLIP_TOP_BOTTOM)
        dim = refl.convert("RGB").point(lambda v: v * 55 // 100)
        self.reflect = Image.merge("RGBA", (*dim.split(), refl.getchannel("A")))
        self.frozen = wx.frozen
        if self.frozen:
            self.water = vgradient(w, h - self.top, self.lit((185, 200, 225), 1.3 if wx.night else 1.0),
                                   self.lit((150, 170, 205), 1.3 if wx.night else 1.0))
            wd = ImageDraw.Draw(self.water)
            for _ in range(w // 10):                                   # drifts of snow on the ice
                x0, y0 = r.uniform(0, w), r.uniform(1, h - self.top - 1)
                wd.line([(x0, y0), (x0 + r.randint(4, 12), y0)], fill=self.snow_color())
        else:
            self.water = vgradient(w, h - self.top, mix(self.sky_bottom, (10, 30, 60), 0.45),
                                   mix(self.sky_top, (2, 10, 25), 0.55))
        self.near = self._near_shore()
        self.sparkles = [[r.uniform(0, w), r.uniform(self.top + 1, h - 1), r.uniform(0, 6)]
                         for _ in range(round(w / 10 * (0.4 + self.windy)))]
        self.ripples: list[list[float]] = []
        summer_day = (not wx.night and wx.season in ("spring", "summer") and not self.frozen
                      and wx.kind in ("clear", "cloudy"))
        self.canoe = [self.core_x(0.55), 1.0] if summer_day else None
        self.loon = [self.core_x(0.75), 22.0, 0.0] if summer_day else None
        self.skater = 0.0 if self.frozen and not wx.night and wx.kind != "storm" else None
        self.smoke = Particles()
        self.puff = 0.0
        self.add_fireflies(w // 22, 15, 24)

    def _near_shore(self) -> Image.Image:
        wx, w, h, r = self.wx, self.w, self.h, self.rng
        near = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(near)
        ground = self.grass()
        edge = self.core_x(0.3)
        for x in range(w):                                             # the bank on the left
            if x < edge:
                top = 21 + max(0.0, (x - edge + 34) / 34) * 6
                d.line([(x, round(top)), (x, h - 1)], fill=A(ground))
        shore = scale(ground, 0.8)
        for x in range(w - 1, round(self.core_x(0.88)), -1):           # rocks and reeds on the right
            top = 28 - min(3, (x - self.core_x(0.88)) / 6)
            d.line([(x, round(top)), (x, h - 1)], fill=A(shore))
        reed = self.lit((60, 100, 40) if wx.season != "winter" else (120, 100, 60))
        x = round(self.core_x(0.9))
        while x < w:                                                   # reeds, in clumps
            tall = r.randint(3, 6) if wx.season != "winter" else r.randint(1, 3)
            d.line([(x, 27 - tall), (x, 27)], fill=A(reed))
            if wx.season in ("summer", "fall") and r.random() < 0.4:
                d.line([(x, 27 - tall), (x, 28 - tall)], fill=A(self.lit((100, 60, 30))))   # a cattail
            x += r.choice((1, 2, 2, 3, 5, 7))
        cx, base = round(self.core_x(0.05)), 25
        logs, roof = self.lit((110, 70, 40)), self.lit((60, 40, 35))
        d.rectangle([cx, base - 7, cx + 13, base], fill=A(logs))
        for y in range(base - 6, base, 2):
            d.line([(cx, y), (cx + 13, y)], fill=A(scale(logs, 0.8)))
        d.polygon([(cx - 2, base - 7), (cx + 6, base - 12), (cx + 15, base - 7)],
                  fill=A(self.snow_color() if wx.snowy_ground else roof))
        d.rectangle([cx + 10, base - 13, cx + 11, base - 10], fill=A(self.lit((90, 80, 80))))
        d.rectangle([cx + 2, base - 5, cx + 4, base - 3], fill=A(self.window_color()))
        d.rectangle([cx + 7, base - 5, cx + 9, base], fill=A(self.lit((70, 45, 25))))
        self.chimney = (cx + 10.5, base - 14)
        plank, post = self.lit((130, 95, 60)), self.lit((80, 60, 40))
        x0, x1 = round(self.core_x(0.22)), round(self.core_x(0.4))
        d.line([(x0, 25), (x1, 25)], fill=A(plank))
        for x in range(x0 + 2, x1 + 1, 5):
            d.line([(x, 26), (x, 28)], fill=A(post))
        self.dock_end = x1
        if wx.phase in ("night", "dusk"):
            d.point((x1, 24), fill=A((255, 220, 140)))                 # a lantern at the end of the dock
        return near

    def step(self, dt):
        super().step(dt)
        wx, r = self.wx, self.rng
        if wx.temp < 55:
            self.puff -= dt
            if self.puff <= 0:
                self.puff = 0.3
                self.smoke.add(*self.chimney, self.wind * 0.3 + r.uniform(-1, 1), r.uniform(-5, -3), 2.6,
                               self.lit((150, 150, 160), 1.2))
        self.smoke.step(dt)
        if wx.wet and not self.frozen and r.random() < dt * (6 + 14 * wx.amount):
            self.ripples.append([r.uniform(0, self.w), r.uniform(self.top + 2, self.h - 1), 0.0])
        for rp in self.ripples:
            rp[2] += dt
        self.ripples = [rp for rp in self.ripples if rp[2] < 0.9]
        if self.canoe:
            self.canoe[0] += self.canoe[1] * 2.5 * dt
            if not self.core_x(0.45) < self.canoe[0] < self.core_x(0.85):
                self.canoe[1] = -self.canoe[1]
        if self.loon:
            self.loon[2] += dt
            if self.loon[2] > 9:                                       # under for a while, up somewhere else
                self.loon[:] = [self.core_x(r.uniform(0.5, 0.95)), r.uniform(19, 23), 0.0]
            elif self.loon[2] < 6:
                self.loon[0] -= 1.2 * dt
        if self.skater is not None:
            self.skater += dt

    def image(self):
        img = self.sky_image()
        img.paste(self.far, (0, 0), self.far)
        img.paste(self.water, (0, self.top))
        d = ImageDraw.Draw(img)
        if not self.frozen:
            for k in range(min(self.reflect.height, 8)):              # the trees mirrored, rippling
                shift = round(math.sin(self.t * 1.8 + k * 1.3) * (0.4 + self.windy))
                row = self.reflect.crop((0, k, self.w, k + 1))
                img.paste(row, (shift, self.top + k), row)
            if self.sun_shown:
                sx = self.sun_xy[0]
                glint = (255, 190, 90) if self.wx.phase != "night" else (200, 200, 175)
                if self.wx.phase == "day":
                    glint = (255, 245, 200)
                for y in range(self.top + 1, self.h):                 # the sun's or moon's path
                    if (y + int(self.t * 4)) % 2:
                        spread = 1 + (y - self.top) * 0.5
                        x = sx + math.sin(self.t * 3 + y * 1.7) * spread
                        d.line([(round(x - 1), y), (round(x + 1), y)], fill=scale(glint, 0.75))
            light = mix(self.water.getpixel((0, 0)), (230, 235, 255), 0.35)
            for x, y, p in self.sparkles:
                if math.sin(self.t * 2.5 + p) > 0.4:
                    xx = (x + self.t * 2) % self.w
                    d.line([(round(xx), round(y)), (round(xx) + 1, round(y))], fill=light)
            ring = mix(self.water.getpixel((0, 3)), (220, 230, 255), 0.4)
            for x, y, age in self.ripples:
                rx = 1 + age * 4
                d.ellipse([x - rx, y - rx * 0.35, x + rx, y + rx * 0.35], outline=scale(ring, 1 - age))
        else:
            sx = round(self.core_x(0.64))                              # the ice-fishing shack
            d.rectangle([sx, 21, sx + 5, 25], fill=self.lit((170, 40, 30)))
            d.line([(sx - 1, 21), (sx + 6, 21)], fill=self.snow_color())
            d.point((sx + 2, 23), fill=self.window_color())
            d.line([(sx + 4, 18), (sx + 4, 20)], fill=self.lit((70, 70, 70)))
            if self.skater is not None:
                a = self.skater * 0.45
                x = self.core_x(0.5) + math.sin(a) * (self.core_x(0.18) - self.core_x(0))
                y = 25 + math.sin(2 * a) * 2
                lean = 1 if math.cos(a) > 0 else -1
                coat = self.lit((40, 70, 160))
                d.point((round(x), round(y) - 4), fill=self.lit((230, 190, 160)))
                d.line([(round(x), round(y) - 3), (round(x), round(y) - 1)], fill=coat)
                d.point((round(x) + lean, round(y) - 2), fill=coat)
                d.point((round(x), round(y)), fill=self.lit((40, 40, 45)))
        img.paste(self.near, (0, 0), self.near)
        if self.canoe:
            x, facing = self.canoe
            hull = self.lit((170, 60, 30))
            d.line([(round(x) - 4, 22), (round(x) + 4, 22)], fill=hull)
            d.line([(round(x) - 3, 23), (round(x) + 3, 23)], fill=hull)
            d.point((round(x), 21), fill=self.lit((40, 80, 160)))
            d.point((round(x), 20), fill=self.lit((230, 190, 160)))
            stroke = round(math.sin(self.t * 3) * 2)
            d.line([(round(x) + stroke * int(facing), 21), (round(x) + stroke * int(facing) - 1, 24)], fill=self.lit((120, 90, 50)))
        if self.loon and self.loon[2] < 6:
            x, y, _ = self.loon
            d.line([(round(x), round(y)), (round(x) + 2, round(y))], fill=self.lit((20, 20, 25)))
            d.point((round(x) - 1, round(y) - 1), fill=self.lit((20, 20, 25)))
            d.point((round(x) + 1, round(y)), fill=self.lit((200, 200, 200)))
        self.smoke.draw(d)
        return self.finish(img)


# -- garden ------------------------------------------------------------------------------------

class Garden(Outdoor):
    """A garden by a white picket fence that changes with the seasons and the weather:
    tulips in spring, sunflowers, bees and butterflies in summer, pumpkins and falling
    leaves in fall, a snowman and a cardinal at the feeder in winter; puddles in the rain,
    the sprinkler on a hot day, solar lights and fireflies at night."""

    title = "Garden"
    horizon = 14

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        back = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(back)
        tx = round(self.core_x(0.88))
        big = self.tree(22)
        big = big.resize((big.width * 2, 22), Image.NEAREST)
        back.paste(big, (tx - big.width // 2, 25 - big.height), big)
        self.tree_x = tx
        bush = self.leaf_colors() or [self.lit((60, 70, 50))]
        for x in range(0, w, 7):                                       # shrubs behind the fence
            if not abs(x - tx) < 12 and r.random() < 0.6:
                d.ellipse([x, 10 + r.randint(0, 2), x + r.randint(6, 10), 18], fill=A(r.choice(bush)))
        rail, picket = self.lit((200, 200, 195)), self.lit((232, 232, 226))
        d.line([(0, 17), (w, 17)], fill=A(rail))
        d.line([(0, 22), (w, 22)], fill=A(rail))
        for x in range(r.randrange(3), w, 4):                          # the pickets
            d.rectangle([x, 14, x + 1, 25], fill=A(picket))
            d.point((x, 13), fill=A(picket))
            if wx.snowy_ground:
                d.line([(x, 13), (x + 1, 13)], fill=A(self.snow_color()))
        d.rectangle([0, 25, w, 27], fill=A(self.grass()))
        soil = self.snow_color() if wx.snowy_ground else self.lit((75, 48, 30))
        d.rectangle([0, 28, w, h - 1], fill=A(soil))
        self.puddles: list[tuple[int, int]] = []
        if wx.wet:
            sheen = mix(self.sky_bottom, (60, 70, 90), 0.4)
            for x in range(r.randrange(10), w, r.randint(30, 60)):
                d.ellipse([x, 29, x + r.randint(6, 10), 31], fill=A(sheen))
                self.puddles.append((x, x + 6))
        self.flowers = self._flowers()
        self.back = back
        self.snowman = round(self.core_x(0.3)) if wx.snowy_ground else None
        self.feeder = round(self.core_x(0.68)) if wx.season == "winter" else None
        self.gnome = round(self.core_x(0.56)) if not wx.snowy_ground else None
        warm_day = not wx.night and wx.temp >= 55 and not wx.wet and wx.season in ("spring", "summer")
        self.bees = [[r.uniform(0, w), r.uniform(18, 26), r.uniform(0, 6)] for _ in range(w // 40)] if warm_day else []
        self.flies = [[self.core_x(r.uniform(0.1, 0.9)), r.uniform(8, 22), r.uniform(0, 6),
                       r.choice([(255, 140, 30), (240, 240, 240), (80, 150, 255)])] for _ in range(3)] if warm_day else []
        self.sprinkler = (round(self.core_x(0.44)) if wx.hot and not wx.night and not wx.wet else None)
        self.spray = Particles()
        self.leaves = Particles()
        self.lamps = ([x for x in range(round(self.core_x(0.08)), w, 34)]
                      if wx.phase in ("night", "dusk") else [])
        self.cardinal = 0.0
        self.add_fireflies(w // 20, 14, 27)

    def _flowers(self) -> list[tuple]:
        """(x, height, head color, kind) along the bed."""
        wx, r, out = self.wx, self.rng, []
        if wx.snowy_ground:
            return [(x, r.randint(2, 4), None, "stem") for x in range(r.randrange(4), self.w, r.randint(5, 9))]
        x = r.randrange(3)
        while x < self.w:
            if wx.season == "spring":
                out.append((x, r.randint(3, 6), self.lit(r.choice([(255, 40, 60), (255, 220, 40), (255, 130, 190),
                                                                   (170, 80, 220)])), "tulip"))
            elif wx.season == "summer":
                if r.random() < 0.18:
                    out.append((x, r.randint(11, 15), self.lit((255, 210, 30)), "sunflower"))
                else:
                    out.append((x, r.randint(3, 7), self.lit(r.choice([(255, 255, 255), (255, 50, 70), (180, 120, 255),
                                                                       (255, 150, 40)])), "daisy"))
            elif wx.season == "fall":
                if r.random() < 0.2:
                    out.append((x, 0, self.lit((235, 110, 20)), "pumpkin"))
                else:
                    out.append((x, r.randint(2, 3), self.lit(r.choice([(230, 120, 20), (150, 30, 50), (240, 200, 40)])),
                                "mum"))
            else:
                out.append((x, r.randint(2, 4), None, "stem"))
            x += r.randint(3, 6)
        return out

    def step(self, dt):
        super().step(dt)
        r, wx = self.rng, self.wx
        for b in self.bees:
            b[2] += dt
            b[0] += math.sin(b[2] * 1.7) * 9 * dt
            b[1] = 22 + math.sin(b[2] * 2.9) * 4
        for f in self.flies:
            f[2] += dt
            f[0] += math.sin(f[2] * 0.6) * 6 * dt
            f[1] += math.cos(f[2] * 1.1) * 4 * dt
            f[1] = max(4, min(24, f[1]))
        if self.sprinkler is not None:
            a = math.sin(self.t * 0.8) * 1.1                            # the sprinkler sweeps back and forth
            for _ in range(2):
                v = r.uniform(18, 24)
                self.spray.add(self.sprinkler, 26, math.sin(a) * v, -math.cos(a) * v, 1.3,
                               self.lit((150, 200, 255)), gravity=40)
        self.spray.step(dt)
        if wx.season in ("fall", "spring") and not wx.wet and r.random() < dt * 3:
            colors = self.leaf_colors()
            self.leaves.add(self.tree_x + r.uniform(-12, 12), r.uniform(4, 12), self.wind * 0.6 + r.uniform(-3, 3),
                            r.uniform(3, 6), 4.0, r.choice(colors[2:] if wx.season == "spring" else colors), gravity=0)
        self.leaves.step(dt)
        self.cardinal += dt

    def image(self):
        img = self.sky_image()
        img.paste(self.back, (0, 0), self.back)
        d = ImageDraw.Draw(img)
        stem = self.lit((40, 110, 40) if not self.wx.snowy_ground else (100, 85, 60))
        sway = self.windy * 1.5 + 0.3
        for x, hgt, color, kind in self.flowers:
            dx = round(math.sin(self.t * 1.3 + x * 0.4) * sway)
            if kind == "pumpkin":
                d.ellipse([x, 27, x + 4, 30], fill=color)
                d.point((x + 2, 26), fill=stem)
                continue
            top = 28 - hgt
            d.line([(x, 28), (x + dx, top)], fill=stem)
            if kind == "tulip":
                d.rectangle([x + dx, top - 1, x + dx + 1, top], fill=color)
            elif kind == "sunflower":
                d.ellipse([x + dx - 1, top - 2, x + dx + 2, top + 1], fill=color)
                d.point((x + dx, top - 1), fill=self.lit((90, 50, 20)))
                d.point((x + 1, top + 5), fill=stem)
            elif kind == "daisy":
                d.point((x + dx, top), fill=color)
                d.point((x + dx, top - 1), fill=scale(color, 0.8))
            elif kind == "mum":
                d.rectangle([x + dx - 1, top - 1, x + dx + 1, top], fill=color)
            elif self.wx.snowy_ground:
                d.point((x + dx, top), fill=self.snow_color())
        if self.snowman is not None:
            self._snowman(d, self.snowman)
        if self.gnome is not None:
            g = self.gnome
            d.polygon([(g - 1, 25), (g, 22), (g + 1, 25)], fill=self.lit((220, 30, 30)))
            d.point((g, 25), fill=self.lit((240, 200, 170)))
            d.line([(g - 1, 26), (g + 1, 26)], fill=self.lit((235, 235, 235)))
            d.line([(g - 1, 27), (g + 1, 27)], fill=self.lit((40, 80, 180)))
        if self.feeder is not None:
            fx = self.feeder
            d.line([(fx, 19), (fx, 28)], fill=self.lit((90, 70, 50)))
            d.rectangle([fx - 2, 17, fx + 2, 19], fill=self.lit((140, 100, 60)))
            d.line([(fx - 3, 16), (fx + 3, 16)], fill=self.snow_color() if self.wx.snowy_ground else self.lit((100, 60, 40)))
            if not self.wx.night:
                hop = (self.cardinal % 5) < 0.3
                d.rectangle([fx + 3, 18 - hop, fx + 4, 19 - hop], fill=self.lit((230, 20, 20), 1.2))
                d.point((fx + 5, 18 - hop), fill=self.lit((255, 160, 40)))
        if self.sprinkler is not None:
            d.point((self.sprinkler, 27), fill=self.lit((80, 80, 90)))
        self.spray.draw(d)
        self.leaves.draw(d)
        for x in self.lamps:                                           # solar lights along the bed
            d.point((x, 29), fill=self.lit((60, 60, 60), 2))
            d.point((x, 28), fill=(255, 220, 140))
        for x, y, p in self.bees:
            xx = round(x) % self.w
            d.point((xx, round(y)), fill=(255, 210, 30) if int(self.t * 12 + p) % 2 else (40, 30, 10))
        for x, y, p, c in self.flies:
            open_ = math.sin(self.t * 14 + p) > 0
            d.point((round(x), round(y)), fill=self.lit((40, 30, 20)))
            if open_:
                d.point((round(x) - 1, round(y) - 1), fill=self.lit(c))
                d.point((round(x) + 1, round(y) - 1), fill=self.lit(c))
            else:
                d.point((round(x), round(y) - 1), fill=self.lit(c))
        return self.finish(img)

    def _snowman(self, d, x):
        white = self.snow_color()
        d.ellipse([x - 3, 25, x + 3, 30], fill=white)
        d.ellipse([x - 2, 21, x + 2, 25], fill=white)
        d.ellipse([x - 2, 18, x + 1, 21], fill=white)
        d.rectangle([x - 2, 16, x + 1, 17], fill=(15, 15, 18))
        d.line([(x - 3, 18), (x + 2, 18)], fill=(15, 15, 18))
        d.point((x + 2, 19), fill=self.lit((255, 130, 20), 1.3))
        d.line([(x - 2, 21), (x + 2, 21)], fill=self.lit((200, 30, 30), 1.3))


# -- campfire ----------------------------------------------------------------------------------

class Campfire(Outdoor):
    """Camping under the real sky: a crackling fire with sparks, two campers roasting
    marshmallows (they hide in the tent when it rains), the tent, an owl in the pines,
    stars and shooting stars on clear nights, fireflies on warm ones."""

    title = "Campfire"
    horizon = 20

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        back = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(back)
        for depth, k in ((0, 0.55), (1, 0.8)):                         # two rows of pines
            x = r.randrange(3)
            while x < w:
                t = self.pine(r.randint(9, 15) - depth * 2, k)
                back.paste(t, (x - t.width // 2, 23 - t.height - depth), t)
                x += r.randint(3, 6)
        ground = self.grass()
        d.rectangle([0, 23, w, h - 1], fill=A(ground))
        self.fire_x = round(self.core_x(0.5))
        d.ellipse([self.fire_x - 12, 26, self.fire_x + 12, 31], fill=A(mix(ground, self.lit((90, 70, 50)), 0.6)))
        tx = round(self.core_x(0.18))
        canvas = self.lit((210, 110, 40))
        d.polygon([(tx - 8, 29), (tx, 19), (tx + 8, 29)], fill=A(canvas))
        d.polygon([(tx - 2, 29), (tx, 23), (tx + 2, 29)], fill=A(scale(canvas, 0.5)))
        if wx.snowy_ground:
            d.line([(tx - 8, 29), (tx, 19), (tx + 8, 29)], fill=A(self.snow_color()))
        d.line([(tx + 8, 29), (tx + 11, 30)], fill=A(self.lit((150, 150, 150))))
        self.tent_x = tx
        ox = round(self.core_x(0.88))
        d.line([(ox, 23), (ox, 9)], fill=A(self.lit((60, 42, 28), 0.8)))   # the owl's dead tree
        d.line([(ox, 13), (ox - 5, 11)], fill=A(self.lit((60, 42, 28), 0.8)))
        self.owl = (ox - 3, 8)
        log = self.lit((100, 65, 35))
        fx = self.fire_x
        for x0 in (fx - 16, fx + 10):
            d.rectangle([x0, 29, x0 + 6, 30], fill=A(log))
        stone = self.lit((120, 120, 125))
        for k in range(8):
            a = k * math.tau / 8
            d.point((round(fx + math.cos(a) * 4), round(29 + math.sin(a) * 1.4)), fill=A(stone))
        d.line([(fx - 3, 29), (fx + 3, 28)], fill=A(log))
        d.line([(fx - 3, 28), (fx + 3, 29)], fill=A(log))
        self.back = back
        self.indoors = wx.wet                                          # in the rain they're in the tent
        self.power = 0.35 if wx.wet else (0.6 if wx.phase == "day" else 1.0)
        self.flames = Particles()
        self.sparks = Particles()
        self.smoke = Particles()
        self.dark = wx.phase in ("night", "dusk", "dawn")
        self.glows = []
        if self.dark:
            for k in (0.75, 0.88, 1.0):                                # the fire's light on the ground
                g = Image.new("RGB", (60, 20))
                gd = ImageDraw.Draw(g)
                for rr in range(10, 0, -1):
                    v = (1 - rr / 10) ** 1.6 * k * self.power
                    gd.ellipse([30 - rr * 3, 14 - rr, 30 + rr * 3, 14 + rr], fill=scale((150, 70, 20), v))
                self.glows.append(g)
        self.marsh = 0.0
        self.spawn = 0.0
        self.shooting: list[float] | None = None
        self.next_shot = r.uniform(3, 8)
        self.add_fireflies(w // 20, 14, 26)

    def step(self, dt):
        super().step(dt)
        r, fx = self.rng, self.fire_x
        self.spawn += 30 * self.power * dt
        while self.spawn >= 1:
            self.spawn -= 1
            self.flames.add(fx + r.uniform(-2.5, 2.5), 28, r.uniform(-2, 2) + self.wind * 0.1, r.uniform(-14, -8),
                            r.uniform(0.25, 0.55) * (0.6 + 0.4 * self.power), (255, 200, 80))
        if r.random() < dt * 3 * self.power:
            self.sparks.add(fx + r.uniform(-1, 1), 25, r.uniform(-3, 3) + self.wind * 0.2, r.uniform(-18, -10), 1.2,
                            (255, 180, 60), gravity=4)
        if r.random() < dt * (6 if self.wx.wet or self.wx.phase == "day" else 1.5):
            self.smoke.add(fx + r.uniform(-1, 1), 23, self.wind * 0.4 + r.uniform(-1, 1), r.uniform(-6, -3), 3.0,
                           self.lit((120, 120, 128), 1.3))
        self.flames.step(dt)
        self.sparks.step(dt)
        self.smoke.step(dt)
        self.marsh = (self.marsh + dt) % 14
        if self.wx.night and self.gray < 0.5:
            self.next_shot -= dt
            if self.next_shot <= 0 and self.shooting is None:
                self.shooting, self.next_shot = [r.uniform(self.w * 0.2, self.w), r.uniform(0, 6), 0.0], r.uniform(6, 14)
            if self.shooting:
                self.shooting[2] += dt
                if self.shooting[2] > 0.8:
                    self.shooting = None

    def image(self):
        img = self.sky_image()
        d = ImageDraw.Draw(img)
        if self.shooting:
            sx, sy, age = self.shooting
            for k in range(8):
                d.point((round(sx - age * 70 + k * 1.5), round(sy + age * 22 - k * 0.5)), fill=scale((255, 255, 230), 1 - k / 8))
        img.paste(self.back, (0, 0), self.back)
        if self.glows:
            g = self.glows[int(self.t * 9 + math.sin(self.t * 13) * 2) % 3]
            box = (self.fire_x - 30, 14, self.fire_x + 30, 34)
            part = img.crop(box)
            img.paste(ImageChops.add(part, g.resize(part.size) if part.size != g.size else g), box[:2])
        d = ImageDraw.Draw(img)
        self.smoke.draw(d)
        fx = self.fire_x
        core = (255, 230, 140) if self.power > 0.5 else (255, 160, 60)
        d.line([(fx - 2, 28), (fx + 2, 28)], fill=core)
        for x, y, _, _, life, max_life, _, _ in self.flames.items:
            k = life / max_life
            d.point((round(x), round(y)), fill=(255, round(70 + 170 * k), round(50 * k * k)))
        self.sparks.draw(d)
        if self.indoors:
            if self.dark:                                              # a lantern on in the tent
                tx = self.tent_x
                d.polygon([(tx - 6, 28), (tx, 21), (tx + 6, 28)], fill=(170, 100, 40))
                d.point((tx - 2, 26), fill=(40, 25, 20))
                d.point((tx + 2, 26), fill=(40, 25, 20))
        else:
            self._campers(d)
        if self.wx.phase in ("night", "dusk"):
            ox, oy = self.owl
            d.rectangle([ox, oy, ox + 2, oy + 3], fill=self.lit((110, 80, 50), 1.4))
            if (self.t % 4) > 0.2:
                d.point((ox, oy + 1), fill=(255, 210, 40))
                d.point((ox + 2, oy + 1), fill=(255, 210, 40))
        return self.finish(img)

    def _campers(self, d):
        fx = self.fire_x
        warm = (255, 150, 70)
        for x, coat, facing in ((fx - 13, (40, 90, 160), 1), (fx + 13, (150, 40, 40), -1)):
            shade = mix(self.lit(coat), warm, 0.35 if self.dark else 0.0)
            d.rectangle([x - 1, 25, x + 1, 28], fill=shade)
            d.point((x, 24), fill=mix(self.lit((230, 185, 150)), warm, 0.3 if self.dark else 0.0))
            d.point((x, 23), fill=self.lit((60, 40, 30)))
        stick_end = (fx - 5, 25)                                       # a marshmallow on a stick
        d.line([(fx - 12, 26), stick_end], fill=self.lit((120, 90, 60), 1.3))
        m = self.marsh
        color = (250, 250, 240) if m < 5 else ((220, 170, 90) if m < 9 else (120, 70, 30))
        if 9 <= m < 10.5:
            color = (255, 140, 40) if int(self.t * 10) % 2 else (255, 220, 80)     # it caught fire!
        d.point(stick_end, fill=color)
        strum = int(self.t * 4) % 2                                    # the other one plays the guitar
        d.line([(fx + 10, 27), (fx + 13, 26)], fill=self.lit((150, 95, 45), 1.3))
        d.point((fx + 12, 27 - strum), fill=mix(self.lit((230, 185, 150)), warm, 0.3 if self.dark else 0.0))


# -- road trip -----------------------------------------------------------------------------------

class RoadTrip(Outdoor):
    """A station wagon on a road trip under the real sky: hills, trees and telephone poles
    rushing past, cars coming the other way, a highway sign for home, headlights after
    dark, and rain or snow blowing into the windshield."""

    title = "Road trip"
    horizon = 17
    rush = -45.0
    geese = True

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, s = self.wx, rng, self.span
        ground = self.grass()
        far = mix(self.lit(self.ground_color() if not wx.snowy_ground else SNOW), self.sky_bottom, 0.5)
        hills = layer(s, ridge(s, 15, 3, r, 4), far, cap=mix(self.snow_color(), self.sky_bottom, 0.3) if wx.snowy_ground else None,
                      cap_depth=1)
        mid = Image.new("RGBA", (s, self.h), (0, 0, 0, 0))
        md = ImageDraw.Draw(mid)
        md.rectangle([0, 19, s, 21], fill=A(ground))
        x = r.randrange(6)
        while x < s:
            if r.random() < 0.08:                                      # a barn now and then
                md.rectangle([x, 15, x + 6, 20], fill=A(self.lit((150, 30, 25))))
                md.polygon([(x - 1, 15), (x + 3, 12), (x + 7, 15)], fill=A(self.lit((90, 30, 25))))
                x += 12
            t = self.tree(r.randint(6, 9)) if r.random() < 0.7 else self.pine(r.randint(6, 9))
            mid.paste(t, (x - t.width // 2, 20 - t.height), t)
            x += r.randint(5, 16)
        near = Image.new("RGBA", (s, self.h), (0, 0, 0, 0))
        nd = ImageDraw.Draw(near)
        pole = self.lit((90, 70, 50))
        poles = list(range(r.randrange(20), s - 20, 64))
        for px in poles:                                               # telephone poles and their wires
            nd.line([(px, 6), (px, 21)], fill=A(pole))
            nd.line([(px - 2, 7), (px + 2, 7)], fill=A(pole))
        wire = self.lit((40, 40, 45), 1.5)
        for a, b in zip(poles, poles[1:] + [poles[0] + s]):
            for k in range(b - a):
                sag = math.sin(math.pi * k / (b - a)) * 2.5
                nd.point(((a + k) % s, round(7 + sag)), fill=A(wire))
        sign_x = r.randrange(s // 3, s - 40)
        place = str(options.get("city_name") or "HOME").upper()[:12]
        label = text_image(f"{place} {r.randint(3, 40)}", (235, 235, 235), FONT_3X5)
        sw = label.width + 4
        nd.rectangle([sign_x, 9, sign_x + sw, 16], fill=A(self.lit((20, 110, 60), 1.3)))
        nd.rectangle([sign_x, 9, sign_x + sw, 16], outline=A(self.lit((220, 220, 220))))
        near.paste(label, (sign_x + 2, 11), label)
        for px in (sign_x + 2, sign_x + sw - 2):
            nd.line([(px, 17), (px, 21)], fill=A(self.lit((150, 150, 155))))
        rail = self.lit((160, 160, 165))
        nd.line([(0, 21), (s, 21)], fill=A(rail))
        self.layers = [(hills, 3.0), (mid, 14.0), (near, 48.0)]
        road = self.lit((48, 48, 54) if not wx.wet else (35, 36, 44))
        self.road = Image.new("RGB", (self.w, 10), road)
        rd = ImageDraw.Draw(self.road)
        edge = self.snow_color() if wx.snowy_ground else self.lit((210, 210, 210))
        rd.line([(0, 0), (self.w, 0)], fill=edge)
        rd.line([(0, 8), (self.w, 8)], fill=self.lit((210, 210, 210)))
        rd.line([(0, 9), (self.w, 9)], fill=ground)
        self.car_x = round(self.core_x(0.4))
        self.car = self._car((190, 40, 40))
        self.oncoming: list[list] = []
        self.next_car = r.uniform(1, 4)
        self.dark = wx.phase in ("night", "dusk")
        self.beam = None
        if self.dark:                                                  # the headlights' beam
            beam = Image.new("RGBA", (50, 10), (0, 0, 0, 0))
            bd = ImageDraw.Draw(beam)
            for k, alpha in ((0, 35), (2, 55)):
                bd.polygon([(0, 4), (49, k), (49, 9 - k)], fill=(255, 240, 170, alpha))
            self.beam = beam

    def _car(self, color) -> Image.Image:
        """The station wagon, facing right, with luggage on the roof."""
        body, glass = self.lit(color), self.lit((120, 170, 210)) if not self.wx.night else (25, 30, 45)
        wood = self.lit((150, 100, 50))
        img = Image.new("RGBA", (19, 8), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle([4, 0, 10, 1], fill=A(self.lit((120, 80, 40))))   # luggage
        d.rectangle([2, 2, 14, 3], fill=A(body))
        d.rectangle([3, 2, 7, 3], fill=A(glass))
        d.rectangle([9, 2, 13, 3], fill=A(glass))
        d.rectangle([0, 4, 18, 6], fill=A(body))
        d.line([(1, 5), (13, 5)], fill=A(wood))
        d.point((18, 4), fill=A((255, 240, 170)))
        d.point((0, 5), fill=A((255, 30, 30)))
        return img

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self.next_car -= dt
        if self.next_car <= 0:
            self.next_car = r.uniform(2.5, 7)
            self.oncoming.append([self.w + 20.0, r.choice([(40, 90, 200), (230, 230, 230), (30, 30, 35), (200, 160, 30)])])
        for c in self.oncoming:
            c[0] -= 110 * dt
        self.oncoming = [c for c in self.oncoming if c[0] > -25]

    def image(self):
        img = self.sky_image()
        self.draw_layers(img)
        img.paste(self.road, (0, 22))
        d = ImageDraw.Draw(img)
        off = (self.t * 70) % 14
        dash = self.lit((235, 200, 40))
        x = -off
        while x < self.w:                                              # the center line rushes past
            d.line([(round(x), 26), (round(x) + 6, 26)], fill=dash)
            x += 14
        for x, color in self.oncoming:                                 # cars the other way
            x = round(x)
            body = self.lit(color)
            d.rectangle([x, 22, x + 11, 24], fill=body)
            d.rectangle([x + 3, 21, x + 8, 21], fill=body)
            if self.dark:
                d.point((x, 23), fill=(255, 255, 230))
                d.line([(x - 6, 23), (x - 1, 23)], fill=(90, 90, 70))
            d.point((x + 2, 25), fill=(15, 15, 15))
            d.point((x + 9, 25), fill=(15, 15, 15))
        bump = 1 if (self.t % 1.7) < 0.08 else 0
        cx, cy = self.car_x, 22 - bump
        if self.beam is not None:
            img.paste(self.beam, (cx + 19, cy + 1), self.beam)
        img.paste(self.car, (cx, cy), self.car)
        spin = int(self.t * 20) % 2
        for wx_ in (cx + 4, cx + 14):
            d.ellipse([wx_ - 1, cy + 6, wx_ + 1, cy + 8], fill=(15, 15, 15))
            d.point((wx_ - 1 + 2 * spin, cy + 7), fill=(150, 150, 155))
        if self.wx.wet and self.dark:                                  # lights shine on the wet road
            d.line([(cx + 18, cy + 7), (cx + 18, cy + 9)], fill=(120, 110, 70))
            d.line([(cx, cy + 7), (cx, cy + 9)], fill=(110, 20, 20))
        return self.finish(img)
