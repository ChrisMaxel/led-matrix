"""More pixel-art scenes: a cozy window, a football stadium and a lighthouse (all three
under the real sky, like the farm in outdoors.py), a fireworks show over the water, and
the deep sea.
"""

from __future__ import annotations

import math
from datetime import date, datetime

from PIL import Image, ImageChops, ImageDraw

from ...fonts import FONT_3X5
from .outdoors import SNOW, A, Outdoor
from .scapes import Scape, ridge, scrolled
from .sprites import Particles, mix, paste, scale, sprite, text, vgradient

# -- cozy window -------------------------------------------------------------------------------


class CozyWindow(Outdoor):
    """Inside, looking out of a big window at the real weather: rain running down the glass,
    snow on the houses across the street, frost in the corners when it's freezing, a sunbeam
    on a sunny day. A cat naps on the sill next to a steaming mug, the lamp comes on after
    dark, the clock shows the real time, and in December there are lights on the window."""

    title = "Cozy window"
    horizon = 17

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        od = ImageDraw.Draw(out)
        od.rectangle([0, 18, w, h - 1], fill=A(self.grass()))
        x = r.randrange(6)
        while x < w:                                                   # the houses across the street
            if r.random() < 0.55:
                hw, hh = r.randint(8, 12), r.randint(4, 6)
                top = 18 - hh
                wall = self.lit(r.choice([(150, 60, 50), (90, 110, 140), (170, 150, 110), (110, 120, 90)]))
                od.rectangle([x, top, x + hw, 18], fill=A(wall))
                od.polygon([(x - 1, top), (x + hw // 2, top - 4), (x + hw + 1, top)],
                           fill=A(self.snow_color() if wx.snowy_ground else self.lit((70, 50, 50))))
                for wxx in range(x + 2, x + hw - 1, 4):
                    od.point((wxx, top + 2), fill=A(self.window_color()))
                if self.december and wx.phase in ("night", "dusk"):
                    for k, lx in enumerate(range(x, x + hw + 1, 2)):
                        od.point((lx, top), fill=A([(255, 40, 40), (40, 230, 60), (255, 200, 40), (60, 120, 255)][k % 4]))
                x += hw + r.randint(3, 8)
            else:
                t = self.tree(r.randint(7, 12))
                out.paste(t, (x - t.width // 2, 19 - t.height), t)
                x += r.randint(5, 10)
        self.outside = out
        self.x0, self.x1, self.y0, self.y1 = round(self.core_x(0.2)), round(self.core_x(0.8)), 2, 22
        self.night = wx.phase in ("night", "dusk")
        self.room = self._room()
        self.drops = []
        if wx.wet:
            self.drops = [[r.uniform(self.x0 + 1, self.x1 - 1), r.uniform(self.y0 + 1, self.y1 - 1),
                           r.choice((0.0, 0.0, 0.0, r.uniform(2, 6)))] for _ in range(round((self.x1 - self.x0) * 0.35))]
        self.frost: list[tuple[int, int]] = []
        if wx.temp <= 28:
            panes = self._panes()
            for a, b in zip(panes, panes[1:]):
                for cx, cy in ((a, self.y0), (b, self.y0), (a, self.y1), (b, self.y1), (a, 12), (b, 12)):
                    for _ in range(14):
                        dx, dy = r.uniform(0, 5) ** 1.3, r.uniform(0, 4) ** 1.3
                        x = cx + (dx if cx == a else -dx)
                        y = cy + (dy if cy in (self.y0, 12) else -dy)
                        if self.x0 < x < self.x1 and self.y0 < y < self.y1:
                            self.frost.append((round(x), round(y)))
        self.misty = wx.temp <= 40
        self.beam = None
        if wx.phase == "day" and self.sun_shown:                       # sunlight falling into the room
            beam = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            bd = ImageDraw.Draw(beam)
            a, b = self.x0 + 6, self.x0 + (self.x1 - self.x0) // 2
            bd.polygon([(a, 25), (b, 25), (b + 14, 31), (a + 14, 31)], fill=(255, 230, 150, 45))
            self.beam = beam
        self.glow = None
        if self.night:                                                 # the lamp's warm light on the wall
            g = Image.new("RGB", (44, 32))
            gd = ImageDraw.Draw(g)
            for rr in range(16, 0, -1):
                v = (1 - rr / 16) ** 1.5
                gd.ellipse([22 - rr * 1.4, 12 - rr, 22 + rr * 1.4, 12 + rr], fill=scale((110, 70, 25), v))
            self.glow = g
        self.steam = Particles()
        self.puff = 0.0
        self.mug_x, self.plant_x, self.cat_x = round(self.core_x(0.37)), round(self.core_x(0.27)), round(self.core_x(0.58))

    def _panes(self) -> list[int]:
        n = max(2, round((self.x1 - self.x0) / 24))
        return [self.x0 + round(k * (self.x1 - self.x0) / n) for k in range(n + 1)]

    def _room(self) -> Image.Image:
        w, h, r = self.w, self.h, self.rng
        x0, x1, y0, y1 = self.x0, self.x1, self.y0, self.y1
        wall = (115, 75, 52) if self.night else mix((110, 82, 64), (175, 135, 100), self.light)
        room = Image.new("RGBA", (w, h), A(wall))
        d = ImageDraw.Draw(room)
        for x in range(0, w, 6):                                       # wallpaper stripes
            d.line([(x, 0), (x, h - 1)], fill=A(scale(wall, 0.9)))
        d.rectangle([0, 26, w, h - 1], fill=A(scale(wall, 0.72)))       # wood paneling below
        d.line([(0, 26), (w, 26)], fill=A(scale(wall, 1.15)))
        d.rectangle([x0, y0, x1, y1], fill=(0, 0, 0, 0))               # the glass: see through
        frame = (225, 220, 205) if not self.night else (190, 175, 150)
        d.rectangle([x0, y0, x1, y1], outline=A(frame))
        for x in self._panes()[1:-1]:
            d.line([(x, y0), (x, y1)], fill=A(frame))
        d.line([(x0, 12), (x1, 12)], fill=A(frame))
        d.rectangle([x0 - 3, y1 + 1, x1 + 3, y1 + 2], fill=A((150, 100, 60) if not self.night else (125, 85, 50)))
        cur = (135, 30, 45)
        for a, b in ((x0 - 7, x0 + 1), (x1 - 1, x1 + 7)):              # the curtains
            d.rectangle([a, 0, b, 25], fill=A(cur))
            for x in range(a + 1, b, 2):
                d.line([(x, 1), (x, 25)], fill=A(scale(cur, 0.7)))
        d.line([(x0 - 9, 0), (x1 + 9, 0)], fill=A((185, 150, 70)))
        rx0, rx1 = round(self.core_x(0.42)), round(self.core_x(0.58))
        d.rectangle([rx0, 27, rx1, 31], fill=A((170, 170, 165)))       # the radiator
        for x in range(rx0 + 1, rx1, 2):
            d.line([(x, 27), (x, 31)], fill=A((130, 130, 128)))
        bx = x0 - 46                                                   # a bookshelf
        d.rectangle([bx, 4, bx + 22, 31], fill=A((80, 50, 30)))
        for sy in (11, 19, 27):
            d.line([(bx, sy), (bx + 22, sy)], fill=A((110, 72, 42)))
            x = bx + 1
            while x < bx + 21:
                bh = r.randint(4, 6)
                d.line([(x, sy - 1), (x, sy - bh)], fill=A(r.choice([(170, 40, 40), (40, 80, 150), (40, 120, 60),
                                                                       (200, 170, 60), (120, 60, 130)])))
                x += 1 if r.random() < 0.8 else 2
        lx = self.lamp_x = x0 - 15                                     # a lamp on a little table
        d.rectangle([lx - 4, 20, lx + 4, 21], fill=A((95, 60, 35)))
        d.line([(lx - 3, 22), (lx - 3, 31)], fill=A((95, 60, 35)))
        d.line([(lx + 3, 22), (lx + 3, 31)], fill=A((95, 60, 35)))
        d.rectangle([lx - 1, 15, lx + 1, 19], fill=A((140, 120, 90)))
        shade = (255, 215, 140) if self.night else (210, 195, 160)
        d.polygon([(lx - 4, 15), (lx - 2, 10), (lx + 2, 10), (lx + 4, 15)], fill=A(shade))
        px = x1 + 12                                                   # a little painting
        d.rectangle([px, 5, px + 12, 13], fill=A((190, 150, 60)))
        d.rectangle([px + 1, 6, px + 11, 9], fill=A((90, 140, 200)))
        d.rectangle([px + 1, 10, px + 11, 12], fill=A((60, 120, 60)))
        self.clock_xy = (x1 + 32, 9)
        cx, cy = self.clock_xy
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=A((235, 230, 215)), outline=A((60, 40, 30)))
        fx = x1 + 46                                                   # a big plant in a pot
        d.rectangle([fx - 3, 25, fx + 3, 31], fill=A((170, 80, 50)))
        for k in range(-3, 4):
            d.line([(fx, 25), (fx + k * 2, 25 - (8 - abs(k)))], fill=A((40, 120, 50)))
        return room

    def step(self, dt):
        super().step(dt)
        r = self.rng
        for dr in self.drops:
            if dr[2]:                                                  # a drop running down
                dr[1] += dr[2] * dt
                if dr[1] > self.y1 - 1:
                    dr[0], dr[1] = r.uniform(self.x0 + 1, self.x1 - 1), self.y0 + 1.0
        if self.wx.temp < 65:
            self.puff -= dt
            if self.puff <= 0:
                self.puff = 0.45
                self.steam.add(self.mug_x + 1 + r.uniform(-0.5, 0.5), 19, r.uniform(-1, 1), r.uniform(-3.5, -2.5), 2.4,
                               (150, 150, 155) if self.night else (225, 225, 230))
        self.steam.step(dt)

    def image(self):
        img = self.sky_image()
        img.paste(self.outside, (0, 0), self.outside)
        img = self.finish(img)
        d = ImageDraw.Draw(img)
        drop_c = mix(self.sky_bottom, (210, 225, 255), 0.5)
        for x, y, v in self.drops:
            d.point((round(x), round(y)), fill=drop_c)
            if v:
                d.point((round(x), round(y) - 1), fill=scale(drop_c, 0.6))
        for x, y in self.frost:
            d.point((x, y), fill=(200, 225, 250) if not self.night else (110, 125, 150))
        if self.misty:
            for y in (self.y1 - 2, self.y1 - 1):
                row = img.crop((self.x0, y, self.x1, y + 1))
                img.paste(Image.blend(row, Image.new("RGB", row.size, (200, 205, 215)), 0.35), (self.x0, y))
        img.paste(self.room, (0, 0), self.room)
        if self.glow is not None:
            box = (self.lamp_x - 22, 0, self.lamp_x + 22, 32)
            img.paste(ImageChops.add(img.crop(box), self.glow), box[:2])
        if self.beam is not None:
            img.paste(self.beam, (0, 0), self.beam)
        d = ImageDraw.Draw(img)
        px = self.plant_x                                              # things on the sill
        d.rectangle([px - 2, 20, px + 2, 23], fill=(170, 80, 50))
        for k in (-2, 0, 2):
            sway = round(math.sin(self.t * 0.8 + k) * 0.6)
            d.line([(px, 20), (px + k + sway, 16 + abs(k))], fill=(50, 140, 60) if not self.night else (35, 95, 45))
        mx = self.mug_x
        if self.wx.temp >= 80:                                         # lemonade on a hot day
            d.rectangle([mx, 20, mx + 2, 23], fill=(240, 220, 90))
            d.point((mx + 1, 19), fill=(255, 255, 255))
        else:
            d.rectangle([mx, 21, mx + 2, 23], fill=(200, 45, 45))
            d.point((mx + 3, 22), fill=(200, 45, 45))
        self.steam.draw(d)
        self._cat(d, self.cat_x)
        cx, cy = self.clock_xy
        now = datetime.now()
        for frac, length in (((now.hour % 12 + now.minute / 60) / 12, 2.2), ((now.minute + now.second / 60) / 60, 3.4)):
            a = frac * math.tau - math.pi / 2
            d.line([(cx, cy), (round(cx + math.cos(a) * length), round(cy + math.sin(a) * length))], fill=(30, 25, 25))
        if self.december:                                              # lights along the window
            colors = [(255, 40, 40), (40, 230, 60), (255, 200, 40), (60, 120, 255)]
            for k, x in enumerate(range(self.x0 - 6, self.x1 + 7, 3)):
                if (k + int(self.t * 1.5)) % 5:
                    d.point((x, 1 + (k % 2)), fill=colors[k % 4])
        return img

    def _cat(self, d, x):
        """An orange cat curled up asleep; every so often it lifts its head to look outside."""
        fur, dark, light = (225, 140, 50), (160, 85, 30), (245, 210, 160)
        if self.night:
            fur, dark, light = scale(fur, 0.85), scale(dark, 0.85), scale(light, 0.85)
        looking = (self.t % 11) > 8
        d.rectangle([x + 2, 20, x + 9, 23], fill=fur)
        d.line([(x + 3, 19), (x + 7, 19)], fill=fur)
        for sx in (x + 4, x + 6, x + 8):
            d.point((sx, 21), fill=dark)                               # stripes
        d.line([(x + 1, 23), (x + 8, 23)], fill=light)
        hy = 18 if looking else 20
        d.rectangle([x, hy, x + 2, hy + 2], fill=fur)
        d.point((x, hy - 1), fill=dark)
        d.point((x + 2, hy - 1), fill=dark)
        if looking:
            d.point((x, hy + 1), fill=(170, 220, 60))
        else:
            d.point((x, hy + 1), fill=dark)
        tail = round(math.sin(self.t * 2.5)) if not looking else 1
        d.point((x + 10, 22 - max(0, tail)), fill=dark)


# -- stadium -----------------------------------------------------------------------------------

TEAM_COLORS = {
    "green-gold": ((30, 95, 60), (255, 185, 25)),
    "blue-orange": ((25, 60, 150), (250, 110, 20)),
    "red-gold": ((175, 25, 35), (255, 190, 40)),
    "navy-silver": ((20, 40, 100), (185, 190, 200)),
    "purple-gold": ((85, 35, 145), (255, 190, 40)),
    "black-orange": ((30, 30, 35), (255, 95, 20)),
    "red-white": ((190, 25, 40), (235, 235, 235)),
    "blue-silver": ((0, 85, 175), (185, 190, 200)),
}
TEAM_LABELS = {"green-gold": "Green and gold", "blue-orange": "Blue and orange", "red-gold": "Red and gold",
               "navy-silver": "Navy and silver", "purple-gold": "Purple and gold", "black-orange": "Black and orange",
               "red-white": "Red and white", "blue-silver": "Blue and silver"}


class Stadium(Outdoor):
    """A football game under the real sky: a packed crowd doing the wave, camera flashes,
    light towers and their beams at night, a play run on the field, and on a touchdown,
    fireworks and the score going up. Snow and rain fall through the lights. The home
    team's colors are yours to pick."""

    title = "Stadium"
    horizon = 4

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        self.home, self.trim = TEAM_COLORS.get(options.get("stadium_colors", ""), TEAM_COLORS["green-gold"])
        self.away, self.away_trim = r.choice([v for v in TEAM_COLORS.values() if v[0] != self.home])
        self.lights_on = wx.phase != "day" or wx.kind != "clear"
        k = 0.85 if self.lights_on else self.light                     # the lights keep the bowl bright
        lit = (lambda c: scale(c, k)) if self.lights_on else self.lit
        self.L, self.R = self.core_x(0.06), self.core_x(0.94)
        bowl = Image.new("RGB", (w, h))
        bd = ImageDraw.Draw(bowl)
        concrete = lit((105, 105, 115))
        bd.rectangle([0, 3, w, 4], fill=concrete)
        palette = [lit(self.home), lit(self.trim), lit((230, 230, 230)), lit((205, 160, 130)), lit((120, 85, 65)),
                   lit((55, 55, 65))]
        data = bytes(r.choices(range(6), [30, 18, 10, 12, 8, 22], k=w * 11))
        crowd = Image.frombytes("P", (w, 11), data)
        crowd.putpalette([v for c in palette for v in c])
        crowd = crowd.convert("RGB")
        cd = ImageDraw.Draw(crowd)
        for y in range(1, 11, 2):                                      # rows of seats
            row = crowd.crop((0, y, w, y + 1)).point(lambda v: v * 7 // 10)
            crowd.paste(row, (0, y))
        for x in range(r.randrange(40), w, 44):                        # aisles
            cd.line([(x, 0), (x, 10)], fill=concrete)
        self.crowd = crowd
        bd.rectangle([0, 16, w, 17], fill=lit(self.home))
        bd.line([(0, 17), (w, 17)], fill=lit(self.trim))
        grass = [(45, 135, 55), (38, 118, 48)]
        if wx.snowy_ground:
            grass = [mix(g, SNOW, 0.65) for g in grass]
        for x in range(0, w, 8):                                       # mowing stripes
            bd.rectangle([x, 18, x + 7, h - 1], fill=lit(grass[(x // 8) % 2]))
        end, stripe = lit(self.home), lit(self.trim)
        bd.rectangle([0, 18, round(self.L) - 1, h - 1], fill=end)
        bd.rectangle([round(self.R) + 1, 18, w, h - 1], fill=end)
        for x in range(-14, w, 7):                                     # the end zones' stripes
            for y in range(18, h):
                sx = x + (y - 18)
                if 0 <= sx < self.L - 1 or self.R + 1 < sx < w:
                    bd.point((sx, y), fill=stripe)
        line = lit((235, 235, 235)) if not wx.snowy_ground else lit((200, 210, 225))
        for k10 in range(11):
            x = round(self.L + k10 * (self.R - self.L) / 10)
            bd.line([(x, 18), (x, h - 1)], fill=line)
        bd.line([(0, 18), (w, 18)], fill=line)
        mid = (self.L + self.R) / 2
        bd.ellipse([mid - 4, 23, mid + 4, 26], fill=lit(self.trim))
        for gx in (self.L - 14, self.R + 14):                          # goalposts
            post = lit((255, 215, 40))
            bd.line([(gx, 27), (gx, 9)], fill=post)
        self.bowl = bowl
        self.towers = [round(self.core_x(f)) for f in (-0.5, 0.12, 0.5, 0.88, 1.5)]
        self.beams = None
        if self.lights_on:
            beams = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            bm = ImageDraw.Draw(beams)
            for tx in self.towers:
                bm.polygon([(tx - 2, 2), (tx + 2, 2), (tx + 30, h), (tx - 30, h)], fill=(255, 250, 215, 22))
            self.beams = beams
            self.flake_c, self.rain_c = (245, 245, 255), (175, 185, 215)
        self.score = [r.choice([0, 3, 7, 10, 14, 17, 21]), r.choice([0, 3, 7, 10, 13, 14, 20])]
        self.fireworks = Particles()
        self.party = 0.0
        self.wave = None
        self.next_wave = r.uniform(3, 9)
        self._new_play()

    # -- the play ----------------------------------------------------------------------------

    def _new_play(self):
        r = self.rng
        self.los = self.L + (self.R - self.L) * r.uniform(0.2, 0.5)
        self.play_t = 0.0
        self.passing = r.random() < 0.7
        self.scores = r.random() < 0.6
        self.done = None                                               # "td" or "tackle", once it's over
        los = self.los
        self.off = [[los - 2, 22.0], [los - 2, 25.0], [los - 2, 28.0], [los - 7, 25.0], [los - 2, 20.0]]
        self.dfn = [[los + 2, 22.0], [los + 2, 25.0], [los + 2, 28.0], [los + 8, 25.0], [los + 5, 20.0]]
        self.carrier = 3                                               # the quarterback has it
        self.ball: list[float] | None = None                           # [x0, y0, x1, y1, time]

    def _play_step(self, dt):
        self.play_t += dt
        t = self.play_t
        if self.done:
            if t > (4.5 if self.done == "td" else 2.2):
                self._new_play()
            return
        if t < 2.0:
            return
        qb, wr = self.off[3], self.off[4]
        jitter = math.sin(t * 9) * 0.3
        for k in range(3):                                             # the linemen push
            self.off[k][0] += jitter * dt * 4
            self.dfn[k][0] -= jitter * dt * 4
        if self.passing and self.ball is None and self.carrier == 3:
            if t < 3.2:
                qb[0] -= 6 * dt
            wr[0] += 22 * dt
            if t > 3.4:
                lead = 0.8 * 22
                self.ball = [qb[0], qb[1], wr[0] + lead, wr[1], 0.0]
        elif self.ball is not None:
            wr[0] += 22 * dt
            self.ball[4] += dt
            if self.ball[4] >= 0.8:
                self.ball, self.carrier = None, 4
        else:
            c = self.off[self.carrier]
            c[0] += 21 * dt
            c[1] += (25 - c[1]) * dt * 0.5
            if c[0] >= self.R + 3:
                self.done, self.play_t = "td", 0.0
                self.score[0] += 7
                self.party = 4.0
                return
        target = self.off[self.carrier] if self.ball is None else (self.ball[2], self.ball[3])
        speed = 17.0 if self.scores else 27.0
        for k, p in enumerate(self.dfn):                               # the defense chases
            if k < 3 and t < 3:
                continue
            dx, dy = target[0] - p[0], target[1] - p[1]
            dist = math.hypot(dx, dy) or 1
            p[0] += dx / dist * speed * dt
            p[1] += dy / dist * speed * dt
            if dist < 2 and self.ball is None and not self.scores and t > 3:
                self.done, self.play_t = "tackle", 0.0

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self._play_step(dt)
        if self.party > 0:
            self.party -= dt
            if r.random() < dt * 5:
                self.fireworks.burst(r, self.core_x(r.uniform(0.1, 0.9)), r.uniform(1, 5), 24,
                                     [self.home, self.trim, (255, 255, 255)], speed=16, life=1.0, gravity=10)
        self.fireworks.step(dt)
        self.next_wave -= dt
        if self.wave is None and self.next_wave <= 0:
            self.wave = -10.0
        if self.wave is not None:
            self.wave += 80 * dt
            if self.wave > self.w + 10:
                self.wave, self.next_wave = None, r.uniform(10, 20)

    def image(self):
        img = self.sky_image()
        img.paste(self.bowl.crop((0, 3, self.w, self.h)), (0, 3))
        img.paste(self.crowd, (0, 5))
        if self.wave is not None:                                      # the wave: everyone stands up
            a, b = max(0, round(self.wave) - 5), min(self.w, round(self.wave) + 5)
            if b > a:
                img.paste(self.crowd.crop((a, 0, b, 11)), (a, 4))
        d = ImageDraw.Draw(img)
        flashes = 30 if self.party > 0 else (4 if self.lights_on else 1)
        for _ in range(flashes):
            if self.rng.random() < 0.5:
                d.point((self.rng.randrange(self.w), self.rng.randrange(5, 16)), fill=(255, 255, 255))
        for tx in self.towers:                                         # the light towers
            d.line([(tx, 0), (tx, 4)], fill=self.lit((90, 90, 100), 1.2))
            d.rectangle([tx - 2, 0, tx + 2, 1], fill=(255, 250, 220) if self.lights_on else (150, 150, 140))
        sx = round(self.core_x(0.5))                                   # the scoreboard
        d.rectangle([sx - 13, 0, sx + 13, 6], fill=(10, 10, 12), outline=self.lit((70, 70, 80), 1.2))
        d.rectangle([sx - 11, 2, sx - 10, 4], fill=self.home)
        text(d, f"{self.score[0]:2d}", sx - 8, 1, (255, 220, 120), FONT_3X5)
        d.rectangle([sx + 2, 2, sx + 3, 4], fill=self.away)
        text(d, f"{self.score[1]:2d}", sx + 5, 1, (255, 220, 120), FONT_3X5)
        if self.beams is not None:
            img.paste(self.beams, (0, 0), self.beams)
        d = ImageDraw.Draw(img)
        legs = int(self.t * 8) % 2 if 2 < self.play_t and not self.done else 0
        for team, jersey, helmet in ((self.dfn, (235, 235, 235), self.away), (self.off, self.home, self.trim)):
            for k, (x, y) in enumerate(team):
                jump = 1 if self.done == "td" and team is self.off and int(self.t * 4 + k) % 2 else 0
                self._player(d, x, y - jump, jersey, helmet, legs)
        if self.ball is not None:
            x0, y0, x1, y1, bt = self.ball
            k = bt / 0.8
            d.point((round(x0 + (x1 - x0) * k), round(y0 + (y1 - y0) * k - 3 - math.sin(math.pi * k) * 6)),
                    fill=(150, 85, 40))
        self.fireworks.draw(d)
        if self.done == "td" and int(self.t * 3) % 2:
            text(d, "TOUCHDOWN!", round(self.core_x(0.5)) - 20, 10, self.trim, FONT_3X5)
        return self.finish(img)

    @staticmethod
    def _player(d, x, y, jersey, helmet, legs):
        x, y = round(x), round(y)
        d.line([(x, y - 3), (x + 1, y - 3)], fill=helmet)
        d.rectangle([x, y - 2, x + 1, y - 1], fill=jersey)
        d.point((x + legs, y), fill=(40, 40, 45))


# -- lighthouse --------------------------------------------------------------------------------

class Lighthouse(Outdoor):
    """A lighthouse on a rocky point under the real sky: waves (bigger in the wind)
    breaking on the rocks, gulls and a passing ship by day, the beam sweeping round after
    dark and in fog and storms."""

    title = "Lighthouse"
    horizon = 18
    geese = False

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        wx, r, w, h = self.wx, rng, width, height
        self.sea = vgradient(w, h - self.horizon, mix(self.sky_bottom, self.lit((25, 60, 100)), 0.55),
                             self.lit((6, 22, 48)))
        land = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(land)
        rock = self.lit((80, 75, 78))
        start, top_x = self.core_x(0.58), self.core_x(0.66)
        bumps = ridge(w, 0, 1.2, r, 3)
        for x in range(round(start), w):
            k = min(1.0, (x - start) / max(1, top_x - start))
            top = min(h - 1, round(31 - k * 10 + bumps[x]))
            d.line([(x, top), (x, h - 1)], fill=A(rock))
            if r.random() < 0.3 and top < h - 1:
                d.point((x, r.randint(top + 1, h - 1)), fill=A(scale(rock, 0.7)))
            if wx.snowy_ground:
                d.point((x, round(top)), fill=A(self.snow_color()))
        self.edge = round(start + 3)
        lx = self.lamp_x = round(self.core_x(0.72))
        red, white = self.lit((200, 40, 40)), self.lit((235, 235, 228))
        for y in range(6, 23):                                         # the tower, striped, narrower at the top
            half = 2 + (y - 6) / 16 * 1.5
            d.line([(round(lx - half), y), (round(lx + half), y)], fill=A(red if ((y - 6) // 3) % 2 == 0 else white))
        d.line([(lx - 3, 5), (lx + 3, 5)], fill=A(self.lit((40, 40, 45))))
        d.rectangle([lx - 1, 2, lx + 1, 4], fill=A(self.lit((150, 170, 180))))
        d.polygon([(lx - 2, 2), (lx, 0), (lx + 2, 2)], fill=A(self.lit((150, 30, 30))))
        hx = round(self.core_x(0.8))
        d.rectangle([hx, 17, hx + 8, 22], fill=A(white))
        d.polygon([(hx - 1, 17), (hx + 4, 13), (hx + 9, 17)], fill=A(self.snow_color() if wx.snowy_ground else red))
        d.point((hx + 2, 19), fill=A(self.window_color()))
        d.point((hx + 6, 19), fill=A(self.window_color()))
        self.land = land
        self.beam_on = wx.phase != "day" or wx.kind in ("fog", "storm", "rain", "snow")
        self.beam_a = r.uniform(0, math.tau)
        self.caps = [[r.uniform(0, w), r.uniform(self.horizon + 1, h - 1), r.uniform(0, 6)]
                     for _ in range(round(w / 8 * (0.3 + self.windy)))]
        self.spray = Particles()
        self.next_spray = r.uniform(0.5, 2)
        self.ship = r.uniform(0, w) if wx.kind in ("clear", "cloudy") else None
        self.gulls = ([[r.uniform(0, w), r.uniform(3, 12), r.uniform(0, 6)] for _ in range(3)]
                      if not wx.night and not wx.wet else [])

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self.beam_a += 0.9 * dt
        self.next_spray -= dt
        if self.next_spray <= 0:                                       # a wave breaks on the rocks
            self.next_spray = r.uniform(0.8, 2.5) * (1.4 - self.windy)
            self.spray.burst(r, self.edge, 27, round(8 + 18 * self.windy), [(235, 240, 255), (170, 200, 230)],
                             speed=10 + 10 * self.windy, life=0.8, gravity=30)
        self.spray.step(dt)
        if self.ship is not None:
            self.ship = (self.ship - 2 * dt) % (self.w + 30)
        for g in self.gulls:
            g[0] = (g[0] + 8 * dt) % (self.w + 10)

    def image(self):
        img = self.sky_image()
        img.paste(self.sea, (0, self.horizon))
        d = ImageDraw.Draw(img)
        if self.ship is not None:
            x = round(self.ship) - 15
            hull = self.lit((50, 45, 50), 1.2)
            d.rectangle([x, self.horizon - 1, x + 13, self.horizon], fill=hull)
            d.rectangle([x + 9, self.horizon - 3, x + 12, self.horizon - 2], fill=hull)
            if self.wx.night:
                d.point((x + 10, self.horizon - 3), fill=(255, 230, 150))
        swell = 0.6 + 1.6 * self.windy
        line = mix(self.sea.getpixel((0, 2)), (180, 200, 230), 0.25)
        for y in range(self.horizon + 2, self.h, 2):                   # rolling waves
            off = (self.t * (3 + y * 0.25)) % 10
            lift = round(math.sin(self.t * 1.3 + y) * swell * 0.5)
            for x in range(-10, self.w, 10):
                d.line([(x + off, y + lift), (x + off + 3, y + lift)], fill=line)
        cap = self.lit((230, 235, 245), 1.6 if self.wx.night else 1.0)
        for x, y, p in self.caps:
            if math.sin(self.t * 2 + p) > 0.5:
                xx = (x + self.t * 4) % self.w
                d.line([(round(xx), round(y)), (round(xx) + 1, round(y))], fill=cap)
        if self.sun_shown:
            sx = self.sun_xy[0]
            glint = (200, 200, 175) if self.wx.night else (255, 200, 110)
            for y in range(self.horizon + 1, self.h):
                if (y + int(self.t * 4)) % 2:
                    x = sx + math.sin(self.t * 3 + y * 1.7) * (1 + (y - self.horizon) * 0.5)
                    d.line([(round(x - 1), y), (round(x + 1), y)], fill=scale(glint, 0.7))
        img.paste(self.land, (0, 0), self.land)
        self.spray.draw(d)
        for x, y, p in self.gulls:
            flap = 1 if math.sin(self.t * 8 + p) > 0 else 0
            c = self.lit((235, 235, 235))
            d.point((round(x) - 1, round(y) - flap), fill=c)
            d.point((round(x), round(y)), fill=c)
            d.point((round(x) + 1, round(y) - flap), fill=c)
        if self.beam_on:
            self._beam(img)
        return self.finish(img)

    def _beam(self, img):
        lx, ly = self.lamp_x, 3
        c, s = math.cos(self.beam_a), math.sin(self.beam_a)
        d = ImageDraw.Draw(img)
        if s > 0:                                                      # turned toward us: the lamp blazes
            glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            rr = 1 + s * 4
            gd.ellipse([lx - rr * 1.6, ly - rr, lx + rr * 1.6, ly + rr], fill=(255, 245, 190, round(90 * s)))
            img.paste(glow, (0, 0), glow)
        length = 8 + 300 * abs(c)
        spread = 1.5 + length * 0.05
        way = 1 if c > 0 else -1
        beam = Image.new("RGBA", img.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(beam)
        strength = 0.5 + 0.5 * abs(c)
        for k, alpha in ((1.0, 45), (0.45, 70)):                       # a soft edge round a brighter middle
            bd.polygon([(lx, ly - 1), (lx + way * length, ly - spread * k), (lx + way * length, ly + spread * k),
                        (lx, ly + 1)], fill=(255, 245, 190, round(alpha * strength)))
        img.paste(beam, (0, 0), beam)
        d.rectangle([lx - 1, 2, lx + 1, 4], fill=(255, 245, 190))


# -- fireworks ---------------------------------------------------------------------------------

class Fireworks(Scape):
    """A fireworks show over the water: peonies, rings, golden willows, crackling strobes
    and crossettes that split again, mirrored in the water, a Ferris wheel turning by the
    shore. Red, white and blue on the Fourth of July, gold and silver at New Year."""

    title = "Fireworks"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        w, h, r = width, height, rng
        self.water_y = 23
        self.sky = vgradient(w, h, (3, 3, 18), (20, 14, 46))
        self.add_stars(w // 7, 16)
        city = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(city)
        x = 0
        while x < w:
            bw, bh = r.randint(5, 12), r.randint(3, 10)
            d.rectangle([x, self.water_y - bh, x + bw, self.water_y - 1], fill=(12, 12, 26, 255))
            for wy in range(self.water_y - bh + 1, self.water_y - 1, 2):
                for wx in range(x + 1, x + bw, 2):
                    if r.random() < 0.15:
                        d.point((wx, wy), fill=(120, 100, 50, 255))
            x += bw + r.randint(0, 4)
        self.city = city
        self.wheel = (round(self.core_x(0.86)), 13)
        today = date.today()
        self.new_year = (today.month, today.day) in ((12, 31), (1, 1))
        if (today.month, today.day) == (7, 4):
            self.colors = [(255, 40, 40), (255, 255, 255), (60, 100, 255)]
        elif self.new_year:
            self.colors = [(255, 200, 80), (230, 230, 255), (255, 150, 40), (200, 120, 255)]
        else:
            self.colors = [(255, 50, 60), (255, 170, 30), (255, 240, 80), (60, 230, 90), (60, 160, 255),
                           (200, 90, 255), (255, 110, 200), (240, 240, 255)]
        self.rockets: list[list] = []
        self.sparks: list[list] = []            # [x, y, vx, vy, life, max_life, color, kind, px, py]
        self.smoke: list[list[float]] = []
        self.next_launch = 0.2

    def _burst(self, x, y, kind, color):
        r = self.rng
        second = r.choice(self.colors)
        def add(vx, vy, life, k=kind, c=color):
            self.sparks.append([x, y, vx, vy, life, life, c, k, x, y])
        if kind == "ring":
            n = 26
            for i in range(n):
                a = i * math.tau / n
                add(math.cos(a) * 20, math.sin(a) * 14, 1.2)
        elif kind == "willow":
            for _ in range(34):
                a, v = r.uniform(0, math.tau), r.uniform(6, 15)
                add(math.cos(a) * v, math.sin(a) * v * 0.8, r.uniform(2.0, 2.8), c=(255, 190, 80))
        elif kind == "crossette":
            for i in range(6):
                a = i * math.tau / 6 + r.uniform(-0.2, 0.2)
                add(math.cos(a) * 18, math.sin(a) * 14, 0.55)
        elif kind == "strobe":
            for _ in range(30):
                a, v = r.uniform(0, math.tau), r.uniform(5, 16)
                add(math.cos(a) * v, math.sin(a) * v * 0.8, r.uniform(1.3, 1.8), c=(255, 255, 255))
        elif kind == "palm":
            for i in range(7):
                a = -math.pi / 2 + (i - 3) * 0.45
                add(math.cos(a) * 22, math.sin(a) * 16, 1.4)
        else:                                                          # peony, two colors
            for _ in range(40):
                a, v = r.uniform(0, math.tau), r.uniform(8, 22)
                add(math.cos(a) * v, math.sin(a) * v * 0.8, r.uniform(1.0, 1.5), c=color if r.random() < 0.6 else second)
        self.smoke.append([x, y, 3.0, 4.0])

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self.next_launch -= dt
        if self.next_launch <= 0:
            finale = (self.t % 30) > 26
            self.next_launch = r.uniform(0.12, 0.3) if finale else r.uniform(0.25, 0.8)
            self.rockets.append([self.core_x(r.uniform(0.05, 0.95)), float(self.water_y - 1), -r.uniform(26, 34),
                                 r.uniform(0.55, 0.85), r.choice(self.colors),
                                 r.choice(["peony", "peony", "ring", "willow", "crossette", "strobe", "palm"])])
        live = []
        for rk in self.rockets:
            rk[1] += rk[2] * dt
            rk[2] += 14 * dt
            rk[3] -= dt
            if rk[3] <= 0:
                self._burst(rk[0], rk[1], rk[5], rk[4])
            else:
                live.append(rk)
        self.rockets = live
        keep = []
        for s in self.sparks:
            s[8], s[9] = s[0], s[1]
            drag = 1.6 if s[7] == "willow" else 0.9
            s[2] -= s[2] * drag * dt
            s[3] -= s[3] * drag * dt
            s[3] += (5 if s[7] == "willow" else 10) * dt
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] -= dt
            if s[4] > 0:
                keep.append(s)
            elif s[7] == "crossette":                                  # it splits into four
                for i in range(4):
                    a = i * math.pi / 2 + 0.4
                    keep.append([s[0], s[1], math.cos(a) * 10, math.sin(a) * 8, 0.7, 0.7, s[6], "bit", s[0], s[1]])
        self.sparks = keep[-600:]
        for sm in self.smoke:
            sm[0] += 1.5 * dt
            sm[2] += 1.2 * dt
            sm[3] -= dt
        self.smoke = [sm for sm in self.smoke if sm[3] > 0]

    def image(self):
        img = self.base_image()
        d = ImageDraw.Draw(img)
        for x, y, rad, life in self.smoke:                             # the smoke the bursts leave
            d.ellipse([x - rad, y - rad * 0.7, x + rad, y + rad * 0.7],
                      fill=mix(self._sky(y), (70, 62, 90), 0.18 * life / 4))
        for x, y, _, _, life, max_life, color, kind, px, py in self.sparks:
            k = life / max_life
            if kind == "strobe" and math.sin(self.t * 40 + x * 3) < 0:
                continue
            c = scale(color, k ** 0.4)
            d.point((round(px), round(py)), fill=scale(c, 0.45))
            d.point((round(x), round(y)), fill=c)
        for x, y, _, _, color, _ in self.rockets:
            d.point((round(x), round(y)), fill=(255, 230, 180))
            d.point((round(x), round(y) + 1), fill=(150, 110, 60))
        img.paste(self.city, (0, 0), self.city)
        cx, cy = self.wheel
        d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], outline=(50, 45, 70))
        d.line([(cx - 3, self.water_y - 1), (cx, cy), (cx + 3, self.water_y - 1)], fill=(50, 45, 70))
        for k in range(10):
            a = self.t * 0.4 + k * math.tau / 10
            d.point((round(cx + math.cos(a) * 7), round(cy + math.sin(a) * 7)), fill=self.colors[k % len(self.colors)])
        if self.new_year and 6 < (self.t % 30) < 12:
            from .sprites import text_width
            msg = "HAPPY NEW YEAR"
            text(d, msg, round(self.core_x(0.5) - text_width(msg) / 2), 4, (255, 210, 90))
        n = self.h - self.water_y
        refl = img.crop((0, self.water_y - n, self.w, self.water_y)).transpose(Image.FLIP_TOP_BOTTOM)
        refl = refl.point(lambda v: v * 4 // 10)
        water = Image.new("RGB", (self.w, n), (3, 5, 18))
        for y in range(n):                                             # mirrored in the rippling water
            shift = round(math.sin(self.t * 2.2 + y * 1.4) * 1.5)
            water.paste(refl.crop((0, y, self.w, y + 1)), (shift, y))
        img.paste(ImageChops.add(water, Image.new("RGB", water.size, (3, 5, 18))), (0, self.water_y))
        return img

    def _sky(self, y):
        return self.sky.getpixel((0, max(0, min(self.h - 1, round(y)))))


# -- deep sea ----------------------------------------------------------------------------------

ANGLER = sprite([
    "....kkkkk....",
    "..kkkkkkkkk.k",
    ".kekkkkkkkkkk",
    "wkkkkkkkkkkk.",
    "w.wkkkkkkkkkk",
    ".wwkkkkkkkk.k",
    "..kkkkkkk....",
], {"k": (60, 46, 66), "e": (210, 210, 130), "w": (225, 225, 225)})
ROV = sprite([
    "...yyyy.....",
    ".yyyyyyyy...",
    "yyyybbyyyyy.",
    "yyyyyyyyyyyy",
    ".kk.....kk..",
], {"y": (220, 180, 40), "b": (50, 90, 140), "k": (70, 70, 75)})


class DeepSea(Scape):
    """The deep sea: glowing jellyfish drifting up, an anglerfish and its lure, a little
    submarine with its searchlight, sparkling plankton, marine snow, tube worms and
    glowing corals on the sea floor, and now and then a whale far off in the gloom."""

    title = "Deep sea"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        w, h, r, s = width, height, rng, self.span
        self.sky = vgradient(w, h, (0, 16, 44), (0, 3, 12))
        rays = Image.new("RGBA", (s, h), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rays)
        x = r.randrange(10)
        while x < s:
            rd.polygon([(x, 0), (x + 4, 0), (x - 6, 16), (x - 10, 16)], fill=(60, 120, 170, 20))
            x += r.randint(14, 34)
        self.rays = rays
        floor = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        fd = ImageDraw.Draw(floor)
        bumps = ridge(w, 28.5, 1.2, r, 3)
        for x, top in enumerate(bumps):
            fd.line([(x, round(top)), (x, h - 1)], fill=(14, 16, 24, 255))
        for _ in range(w // 30):                                       # rocks
            x0 = r.uniform(0, w)
            fd.ellipse([x0, 24 + r.uniform(0, 2), x0 + r.randint(6, 14), 31], fill=(10, 12, 20, 255))
        self.floor = floor
        self.worms = []
        for cx in (self.core_x(0.3), self.core_x(0.78), self.core_x(-0.3), self.core_x(1.25)):
            for _ in range(5):
                x = round(cx + r.uniform(-4, 4))
                self.worms.append((x, round(bumps[max(0, min(w - 1, x))]) - r.randint(2, 4), r.uniform(0, 6)))
        self.coral = [(r.randrange(w), r.randint(25, 30), r.uniform(0, 6), r.choice([(60, 220, 255), (190, 90, 255), (90, 255, 160)]))
                      for _ in range(w // 9)]
        self.plankton = [[r.uniform(0, w), r.uniform(0, 26), r.uniform(0, 6)] for _ in range(w // 4)]
        self.snow = [[r.uniform(0, w), r.uniform(0, h), r.uniform(0.8, 2.0)] for _ in range(w // 6)]
        colors = [(255, 80, 200), (80, 220, 255), (170, 100, 255), (255, 150, 80)]
        self.jellies = [[self.core_x(r.uniform(-0.3, 1.3)), r.uniform(4, 28), r.uniform(0, 6), r.choice(colors),
                         r.choice((2, 3, 3, 4))] for _ in range(3 + w // 140)]
        self.angler = [self.w + 10.0, r.uniform(12, 20)]
        self.rov: list[float] | None = None
        self.next_rov = r.uniform(2, 6)
        self.bubbles = Particles()
        self.whale = r.uniform(-120, -60)

    def step(self, dt):
        super().step(dt)
        r = self.rng
        for p in self.snow:
            p[1] += p[2] * dt
            if p[1] > self.h:
                p[0], p[1] = r.uniform(0, self.w), -1.0
        for j in self.jellies:
            j[2] += dt * 2.2
            j[1] -= (0.4 + max(0.0, math.sin(j[2])) * 2.6) * dt        # each pulse pushes it up
            j[0] += math.sin(j[2] * 0.3) * 0.8 * dt
            if j[1] < -10:
                j[0], j[1] = self.core_x(r.uniform(-0.3, 1.3)), self.h + 8.0
        self.angler[0] -= 4 * dt
        self.angler[1] += math.sin(self.t * 0.7) * 1.2 * dt
        if self.angler[0] < -30:
            self.angler = [self.w + r.uniform(10, 80), r.uniform(12, 20)]
        self.next_rov -= dt
        if self.rov is None and self.next_rov <= 0:
            self.rov = [self.core_x(0) - 20.0, r.uniform(5, 10)]
        if self.rov is not None:
            self.rov[0] += 6 * dt
            if r.random() < dt * 4:
                self.bubbles.add(self.rov[0] + 2, self.rov[1], r.uniform(-1, 1), r.uniform(-6, -4), 2.0, (120, 170, 220))
            if self.rov[0] > self.core_x(1) + 20:
                self.rov, self.next_rov = None, r.uniform(8, 16)
        self.bubbles.step(dt)
        self.whale += 3 * dt
        if self.whale > self.w + 60:
            self.whale = r.uniform(-400, -150)

    def image(self):
        img = self.sky.copy()
        part = scrolled(self.rays, self.t * 1.5, self.w)
        img.paste(part, (0, 0), part)
        d = ImageDraw.Draw(img)
        wx = round(self.whale)
        if -50 < wx < self.w:                                          # a whale, far off
            c = (4, 22, 50)
            d.ellipse([wx, 6, wx + 34, 13], fill=c)
            d.polygon([(wx + 32, 9), (wx + 42, 5), (wx + 40, 10), (wx + 42, 14)], fill=c)
        for x, y, _ in self.snow:
            d.point((round(x), round(y)), fill=(40, 55, 75))
        for x, y, p in self.plankton:
            b = math.sin(self.t * 1.7 + p * 5)
            if b > 0.6:
                d.point((round(x), round(y)), fill=scale((60, 220, 255), b * 0.8))
        img.paste(self.floor, (0, 0), self.floor)
        for x, y, p in self.worms:
            sway = round(math.sin(self.t * 1.2 + p))
            d.line([(x, y + 3), (x + sway, y)], fill=(170, 170, 160))
            d.point((x + sway, y - 1), fill=(220, 40, 50))
        for x, y, p, c in self.coral:
            d.point((x, y), fill=scale(c, 0.35 + 0.35 * (0.5 + 0.5 * math.sin(self.t * 1.3 + p))))
        for x, y, p, c, size in self.jellies:
            pulse = 0.5 + 0.5 * math.sin(p)
            bw = size + round(pulse)
            d.chord([x - bw, y - size, x + bw, y + size], 180, 360, fill=scale(c, 0.55))
            d.line([(x - bw + 1, y - size + 1), (x + bw - 1, y - size + 1)], fill=scale(c, 0.9))
            for k in range(3):
                tx = x - bw + 1 + k * (2 * bw - 2) / 2
                for i in range(size + 3):
                    d.point((round(tx + math.sin(self.t * 2 + i * 0.8 + k)), round(y + 1 + i)), fill=scale(c, 0.6 - i * 0.07))
        ax, ay = self.angler
        paste(img, ANGLER, ax, ay)
        bob = math.sin(self.t * 2) * 0.8
        d.line([(round(ax) + 4, round(ay)), (round(ax) + 2, round(ay) - 2), (round(ax), round(ay - 3 + bob))], fill=(60, 46, 66))
        lure = (round(ax) - 1, round(ay - 2 + bob))
        d.ellipse([lure[0] - 2, lure[1] - 2, lure[0] + 2, lure[1] + 2], fill=(25, 60, 40))
        d.point(lure, fill=(200, 255, 140))
        if self.rov is not None:
            rx, ry = self.rov
            cone = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(cone).polygon([(rx + 12, ry + 3), (rx + 40, ry + 12), (rx + 30, ry + 22)],
                                         fill=(200, 230, 255, 35))
            img.paste(cone, (0, 0), cone)
            paste(img, ROV, rx, ry)
            d.point((round(rx) + 12, round(ry) + 3), fill=(255, 255, 220))
        self.bubbles.draw(d)
        return img
