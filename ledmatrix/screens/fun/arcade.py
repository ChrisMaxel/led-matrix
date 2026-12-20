"""Retro arcade 'attract mode' scenes, with original pixel art: a little robot running
and jumping through a level, a starfighter dogfight, a marching alien fleet, and a
logo bouncing off the walls."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from ...fonts import FONT_3X5, FONT_5X7, FONT_TEXT
from .sprites import Animation, Particles, flip, hsv, paste, scale, sprite, text, vgradient

WHITE = (240, 240, 240)


# -- runner ---------------------------------------------------------------------------------

ROBOT_PAL = {"s": (240, 240, 250), "d": (150, 155, 175), "v": (0, 220, 255), "r": (255, 50, 50),
             "o": (255, 130, 30), "k": (20, 20, 35)}
_ROBOT_TOP = [
    "....r....",
    "....k....",
    ".kkkkkkk.",
    "ksssssssk",
    "ksvvvvvsk",
    "ksssssssk",
    ".kkkkkkk.",
    ".kooooook",
    "koooooook",
    ".kkkkkkk.",
]
ROBOT_RUN = [sprite(_ROBOT_TOP + [".dd...dd.", "dd.....dd"], ROBOT_PAL),
             sprite(_ROBOT_TOP + ["..dd.dd..", "..dd.dd.."], ROBOT_PAL)]
ROBOT_JUMP = sprite(_ROBOT_TOP[:7] + ["skooooook", "koooooooks"[:9], ".kkkkkkk.", "..ddddd..", "........."],
                    ROBOT_PAL)
HERO_H = 12
CRITTER = [sprite(["..ppp...", ".ppppp..", "pwpwppp.", "ppppppp.", ".p...p.."],
                  {"p": (180, 60, 220), "w": WHITE}),
           sprite(["..ppp...", ".ppppp..", "pwpwppp.", "ppppppp.", "p.....p."],
                  {"p": (180, 60, 220), "w": WHITE})]
CRATE = sprite(["bbbbbbbb", "bLbbbbLb", "bbLbbLbb", "bbbLLbbb", "bbbLLbbb", "bbLbbLbb", "bLbbbbLb",
                "bbbbbbbb"], {"b": (160, 100, 40), "L": (100, 60, 20)})
SPIKES = sprite(["..w...w.", ".www.www", "wwwwwwww"], {"w": (230, 230, 240)})
COIN = [sprite([".yy.", "yooy", "yooy", "yooy", ".yy."], {"y": (255, 220, 40), "o": (255, 170, 0)}),
        sprite([".y.", "yoy", "yoy", "yoy", ".y."], {"y": (255, 220, 40), "o": (255, 170, 0)}),
        sprite(["y", "y", "y", "y", "y"], {"y": (255, 220, 40)}),
        sprite([".y.", "yoy", "yoy", "yoy", ".y."], {"y": (255, 220, 40), "o": (255, 170, 0)})]


class Runner(Animation):
    """A little robot runs through an endless level by itself: it hops crates, spikes and
    gaps, bounces on critters and grabs coins, with the score counting up at the top."""

    title = "Robot runner"
    SPEED, GRAVITY, JUMP = 46.0, 300.0, -118.0

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.ground = height - 4                              # top of the ground
        self.hero_x = max(12, width // 4)
        self.y, self.vy, self.on_ground = float(self.ground - HERO_H), 0.0, True
        self.scroll = 0.0
        self.things: list[dict] = []                          # obstacles and coins, world x
        self.gaps: list[tuple[float, float]] = []
        self.made_to = float(width * 0.6)
        self.score, self.coins = 0, 0
        self.hi = rng.choice([12000, 25850, 9990, 31400])
        self.fx = Particles()
        self.sky = vgradient(width, height, (10, 25, 80), (50, 100, 180))
        d = ImageDraw.Draw(self.sky)
        for x in range(width):                                # far hills
            hy = height - 8 - round(4 + 3 * math.sin(x / 17) + 2 * math.sin(x / 7))
            d.line([(x, hy), (x, height - 1)], fill=(30, 110, 70))
        self.clouds = [(rng.uniform(0, width), rng.randint(2, 9), rng.randint(6, 12)) for _ in range(max(2, width // 60))]
        self._make(width * 2.0)

    def _make(self, until: float) -> None:
        r = self.rng
        x = self.made_to
        while x < until:
            kind = r.choice(["crate", "spikes", "gap", "critter", "coins", "coins", "crate2"])
            if kind == "gap":
                w = r.randint(10, 20)
                self.gaps.append((x, x + w))
                for k in range(3):
                    self.things.append({"kind": "coin", "x": x + w / 2 - 6 + k * 5, "y": self.ground - 20 - (k % 2) * 2})
                x += w
            elif kind in ("crate", "crate2"):
                self.things.append({"kind": "crate", "x": x, "y": self.ground - 8})
                if kind == "crate2":
                    self.things.append({"kind": "crate", "x": x, "y": self.ground - 16})
                    self.things.append({"kind": "coin", "x": x + 2, "y": self.ground - 30})
                x += 8
            elif kind == "spikes":
                self.things.append({"kind": "spikes", "x": x, "y": self.ground - 3})
                x += 8
            elif kind == "critter":
                self.things.append({"kind": "critter", "x": x, "y": self.ground - 5, "alive": True})
                x += 8
            else:
                for k in range(r.randint(3, 5)):
                    self.things.append({"kind": "coin", "x": x + k * 7, "y": self.ground - 8})
                x += 30
            x += r.randint(28, 60)
        self.made_to = x

    def _blocked_ahead(self, world_x: float) -> bool:
        """Something to jump over just ahead of the robot."""
        for a, b in self.gaps:
            if 0 <= a - world_x < 7:
                return True
        for t in self.things:
            if t["kind"] in ("crate", "spikes") or (t["kind"] == "critter" and t["alive"]):
                if 0 <= t["x"] - world_x < (9 if t["kind"] != "critter" else 12):
                    return True
        return False

    def _over_gap(self, world_x: float) -> bool:
        return any(a < world_x + 2 and world_x + 6 < b for a, b in self.gaps)

    def step(self, dt):
        super().step(dt)
        self.scroll += self.SPEED * dt
        world = self.scroll + self.hero_x
        if self.made_to < self.scroll + self.w * 2:
            self._make(self.scroll + self.w * 3)
            self.things = [t for t in self.things if t["x"] > self.scroll - 20]
            self.gaps = [g for g in self.gaps if g[1] > self.scroll - 20]
        if self.on_ground and self._blocked_ahead(world + 7):
            self.vy, self.on_ground = self.JUMP, False
        if not self.on_ground:
            self.vy += self.GRAVITY * dt
            self.y += self.vy * dt
            floor = self.ground - HERO_H
            for t in self.things:                             # land on top of a crate
                if t["kind"] == "crate" and t["x"] - 6 < world < t["x"] + 7 and self.vy > 0 and \
                        self.y + HERO_H >= t["y"] and self.y + HERO_H - self.vy * dt <= t["y"] + 1:
                    floor = min(floor, t["y"] - HERO_H)
            if self.y >= floor:
                self.y, self.vy, self.on_ground = float(floor), 0.0, True
        elif self.y < self.ground - HERO_H and not any(
                t["kind"] == "crate" and t["x"] - 6 < world < t["x"] + 7 for t in self.things):
            self.on_ground = False                            # walked off a crate
        for t in self.things:
            if t["kind"] == "coin" and abs(t["x"] - world) < 6 and self.y - 2 < t["y"] < self.y + HERO_H + 1:
                t["kind"] = "got"
                self.score += 50
                self.coins += 1
                self.fx.burst(self.rng, self.hero_x + 4, t["y"] + 2, 5, [(255, 230, 80), WHITE], 25, 0.4, 0)
            elif t["kind"] == "critter" and t["alive"] and abs(t["x"] - world) < 7 and self.y + HERO_H >= t["y"]:
                t["alive"] = False
                self.score += 100
                self.vy, self.on_ground = self.JUMP * 0.7, False
                self.fx.burst(self.rng, t["x"] - self.scroll + 4, t["y"] + 2, 10,
                              [(200, 90, 255), WHITE], 35, 0.5, 40)
        for t in self.things:
            if t["kind"] == "critter" and t["alive"]:
                t["x"] -= 8 * dt
        self.score += int(dt * 20)
        self.fx.step(dt)

    def image(self):
        img = self.sky.copy()
        d = ImageDraw.Draw(img)
        for cx, cy, cw in self.clouds:
            x = (cx - self.scroll * 0.2) % (self.w + 20) - 10
            d.ellipse([x, cy, x + cw, cy + 4], fill=(150, 170, 210))
            d.ellipse([x + 3, cy - 2, x + cw - 2, cy + 3], fill=(150, 170, 210))
        # ground with holes
        g = self.ground
        d.rectangle([0, g, self.w - 1, self.h - 1], fill=(130, 80, 40))
        d.line([(0, g), (self.w - 1, g)], fill=(60, 200, 70))
        for x in range(-(int(self.scroll) % 6), self.w, 6):
            d.point((x + 2, g + 2), fill=(100, 60, 30))
        for a, b in self.gaps:
            x0, x1 = a - self.scroll, b - self.scroll
            if x1 >= 0 and x0 < self.w:
                d.rectangle([x0, g, x1, self.h - 1], fill=(20, 40, 90))
        for t in self.things:
            x = t["x"] - self.scroll
            if not -10 < x < self.w + 2:
                continue
            if t["kind"] == "crate":
                paste(img, CRATE, x, t["y"])
            elif t["kind"] == "spikes":
                paste(img, SPIKES, x, t["y"])
            elif t["kind"] == "coin":
                c = COIN[int(self.t * 8 + t["x"]) % 4]
                paste(img, c, x + (4 - c.width) // 2, t["y"])
            elif t["kind"] == "critter" and t["alive"]:
                paste(img, CRITTER[int(self.t * 5) % 2], x, t["y"])
        hero = ROBOT_JUMP if not self.on_ground else ROBOT_RUN[int(self.t * 10) % 2]
        paste(img, hero, self.hero_x - 2, self.y)
        self.fx.draw(d)
        text(d, f"SCORE {self.score:06d}", 1, 0, WHITE, FONT_3X5)
        paste(img, COIN[0], 60, 0)
        text(d, f"x{self.coins:02d}", 66, 0, WHITE, FONT_3X5)
        if self.w >= 160:
            hi = f"HI {max(self.hi, self.score):06d}"
            text(d, hi, self.w - FONT_3X5.text_width(hi) - 1, 0, (255, 220, 80), FONT_3X5)
        return img


# -- space battle -------------------------------------------------------------------------

ARROW = sprite([
    "bb.......",
    ".bwww....",
    "rbwwwwwwc",
    ".bwww....",
    "bb.......",
], {"b": (40, 110, 255), "w": (210, 225, 255), "r": (255, 120, 40), "c": (0, 230, 255)})
MANTA = flip(sprite([
    "....rr...",
    "..rrrrro.",
    "yrrwwrrro",
    "..rrrrro.",
    "....rr...",
], {"r": (230, 50, 40), "w": (255, 200, 150), "o": (255, 170, 40), "y": (255, 240, 120)}))
CRUISER = sprite([
    "..........gggggg..............",
    "......gggggggggggggggg........",
    "gggggggwgggwgggwgggwgggggggg..",
    "ddddddddddddddddddddddddddddddd",
    "..dddddddddddddddddddddddddd..",
], {"g": (90, 95, 110), "w": (255, 220, 120), "d": (60, 62, 75)})


class SpaceBattle(Animation):
    """Two starfighter squadrons dogfighting across a scrolling starfield: laser bolts,
    explosions, and a capital ship drifting past in the background now and then."""

    title = "Space battle"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.stars = [[rng.uniform(0, width), rng.randrange(height), rng.choice([6, 14, 30])]
                      for _ in range(width // 4)]
        n = max(2, min(5, width // 80))
        self.ships = [self._ship(side, anywhere=True) for side in ("blue", "red") for _ in range(n)]
        self.bolts: list[list] = []
        self.fx = Particles()
        self.cruiser: float | None = None
        self.next_cruiser = rng.uniform(3, 8)

    def _ship(self, side, anywhere=False):
        r = self.rng
        x = r.uniform(0, self.w) if anywhere else (-10 if r.random() < 0.5 else self.w + 2)
        return {"side": side, "x": x, "y": r.uniform(3, self.h - 8), "vx": r.choice([-1, 1]) * r.uniform(20, 32),
                "vy": 0.0, "cool": r.uniform(0.3, 1.2), "dead": 0.0, "weave": r.uniform(0, 6)}

    def step(self, dt):
        super().step(dt)
        r = self.rng
        for s in self.stars:
            s[0] -= s[2] * dt
            if s[0] < 0:
                s[0], s[1] = self.w, r.randrange(self.h)
        for s in self.ships:
            if s["dead"] > 0:
                s["dead"] -= dt
                if s["dead"] <= 0:
                    s.update(self._ship(s["side"]))
                continue
            foes = [o for o in self.ships if o["side"] != s["side"] and o["dead"] <= 0]
            if foes:
                target = min(foes, key=lambda o: abs(o["x"] - s["x"]) + 3 * abs(o["y"] - s["y"]))
                ahead = 1 if s["vx"] > 0 else -1
                # chase: get behind the target and line up
                want_y = target["y"] + math.sin(self.t * 1.5 + s["weave"]) * 3
                s["vy"] += max(-60, min(60, (want_y - s["y"]) * 3)) * dt
                s["vy"] *= 0.92
                dx = target["x"] - s["x"]
                if dx * ahead < -25 and r.random() < dt * 0.8:    # overshot: turn around
                    s["vx"] = -s["vx"]
                s["cool"] -= dt
                if s["cool"] <= 0 and 0 < dx * ahead < 120 and abs(target["y"] - s["y"]) < 3:
                    s["cool"] = r.uniform(0.35, 0.9)
                    self.bolts.append([s["x"] + (9 if ahead > 0 else -1), s["y"] + 2, 140 * ahead,
                                       s["side"], 1.2])
            s["x"] += s["vx"] * dt
            s["y"] = max(1, min(self.h - 6, s["y"] + s["vy"] * dt))
            if s["x"] < -12 or s["x"] > self.w + 12:
                s["vx"] = -s["vx"]
        for b in self.bolts:
            b[0] += b[2] * dt
            b[4] -= dt
            for s in self.ships:
                if s["side"] != b[3] and s["dead"] <= 0 and s["x"] - 1 <= b[0] <= s["x"] + 9 and \
                        s["y"] - 1 <= b[1] <= s["y"] + 5:
                    s["dead"] = r.uniform(1.5, 3.0)
                    b[4] = 0
                    self.fx.burst(r, s["x"] + 4, s["y"] + 2, 18,
                                  [(255, 240, 160), (255, 160, 40), (255, 60, 20), WHITE], 40, 0.9, 0)
        self.bolts = [b for b in self.bolts if b[4] > 0 and -5 < b[0] < self.w + 5]
        self.fx.step(dt)
        self.next_cruiser -= dt
        if self.cruiser is None and self.next_cruiser <= 0:
            self.cruiser = float(self.w + 2)
        if self.cruiser is not None:
            self.cruiser -= 7 * dt
            if self.cruiser < -40:
                self.cruiser, self.next_cruiser = None, r.uniform(15, 30)

    def image(self):
        img = Image.new("RGB", (self.w, self.h))
        d = ImageDraw.Draw(img)
        for x, y, speed in self.stars:
            d.point((round(x), y), fill=scale(WHITE, {6: 0.3, 14: 0.55, 30: 0.9}[speed]))
        if self.cruiser is not None:
            paste(img, CRUISER, self.cruiser, self.h - 10)
            if (self.t % 1.0) < 0.5:
                d.point((round(self.cruiser) + 1, self.h - 8), fill=(255, 40, 40))
        for b in self.bolts:
            color = (0, 230, 255) if b[3] == "blue" else (255, 50, 50)
            x = round(b[0])
            d.line([(x, round(b[1])), (x + (3 if b[2] > 0 else -3), round(b[1]))], fill=color)
        for s in self.ships:
            if s["dead"] > 0:
                continue
            spr = ARROW if s["side"] == "blue" else MANTA
            if (s["vx"] < 0) == (s["side"] == "blue"):
                spr = flip(spr)
            paste(img, spr, s["x"], s["y"])
            # engine glow behind the ship
            tail = s["x"] - 1 if s["vx"] > 0 else s["x"] + 9
            d.point((round(tail), round(s["y"]) + 2), fill=(255, 140, 40) if int(self.t * 12) % 2 else (255, 220, 120))
        self.fx.draw(d)
        return img


# -- alien march --------------------------------------------------------------------------

ALIENS = [
    [["..a..a..", "...aa...", "..aaaa..", ".aawwaa.", "aaaaaaaa", ".a.aa.a."],
     ["..a..a..", "...aa...", "..aaaa..", ".aawwaa.", "aaaaaaaa", "a..aa..a"]],
    [["..bbbb..", ".bbbbbb.", "bbwbbwbb", "bbbbbbbb", ".b.bb.b.", "b......b"],
     ["..bbbb..", ".bbbbbb.", "bbwbbwbb", "bbbbbbbb", ".b.bb.b.", ".b....b."]],
    [["...cc...", ".cccccc.", "cccwwccc", "cccccccc", ".cc..cc.", "c......c"],
     ["...cc...", ".cccccc.", "cccwwccc", "cccccccc", ".cc..cc.", ".c....c."]],
]
ALIEN_COLORS = [(120, 255, 120), (80, 200, 255), (255, 120, 220)]
CANNON = sprite(["....g....", "...ggg...", ".ggggggg.", "ggggggggg"], {"g": (60, 255, 120)})
SAUCER = sprite(["...rrr...", ".rrrrrrr.", "rwrwrwrwr", ".rr...rr."], {"r": (255, 60, 60), "w": (255, 230, 120)})


class AlienMarch(Animation):
    """An arcade attract screen: rows of aliens march side to side and creep down while
    a little cannon picks them off, with bombs, a saucer and the score at the top."""

    title = "Alien march"

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.frames = [[sprite(f, {k: ALIEN_COLORS[n], "w": WHITE}) for f in pair]
                       for n, (pair, k) in enumerate(zip(ALIENS, "abc"))]
        self.score, self.wave = 0, 1
        self.fx = Particles()
        self.cannon_x, self.cannon_dead = width / 2, 0.0
        self.shots: list[list[float]] = []
        self.bombs: list[list[float]] = []
        self.saucer: float | None = None
        self.banner = 1.5
        self._wave()

    def _wave(self):
        cols = max(4, min(11, (self.w - 30) // 14))
        self.cols = cols
        self.aliens = [{"row": row, "col": col, "alive": True} for row in range(3) for col in range(cols)]
        self.ox, self.oy, self.dir = 4.0, 5.0, 1
        self.step_wait, self.anim = 0.0, 0

    def _pos(self, a):
        return self.ox + a["col"] * 13, self.oy + a["row"] * 7

    def step(self, dt):
        super().step(dt)
        r = self.rng
        self.banner = max(0.0, self.banner - dt)
        alive = [a for a in self.aliens if a["alive"]]
        if not alive or self.oy + 3 * 7 > self.h - 6:
            self.wave += 1
            self.banner = 1.5
            self._wave()
            return
        self.step_wait += dt
        interval = 0.08 + 0.35 * len(alive) / len(self.aliens)
        if self.step_wait >= interval:
            self.step_wait = 0.0
            self.anim ^= 1
            xs = [self._pos(a)[0] for a in alive]
            if (self.dir > 0 and max(xs) + 10 >= self.w) or (self.dir < 0 and min(xs) - 2 <= 0):
                self.dir, self.oy = -self.dir, self.oy + 1
            else:
                self.ox += 2 * self.dir
        # the cannon lines up under an alien and fires
        if self.cannon_dead > 0:
            self.cannon_dead -= dt
        else:
            target = min(alive, key=lambda a: abs(self._pos(a)[0] + 4 - self.cannon_x))
            tx = self._pos(target)[0] + 4
            self.cannon_x += max(-30 * dt, min(30 * dt, tx - self.cannon_x))
            if abs(tx - self.cannon_x) < 2 and not self.shots:
                self.shots.append([self.cannon_x, self.h - 5])
        for s in self.shots:
            s[1] -= 70 * dt
            for a in alive:
                ax, ay = self._pos(a)
                if ax <= s[0] <= ax + 8 and ay <= s[1] <= ay + 6:
                    a["alive"], s[1] = False, -10
                    self.score += (3 - a["row"]) * 10
                    self.fx.burst(r, ax + 4, ay + 3, 10, [ALIEN_COLORS[a["row"]], WHITE], 30, 0.5, 0)
                    break
            if self.saucer is not None and abs(s[0] - self.saucer - 4) < 5 and s[1] < 4:
                self.fx.burst(r, self.saucer + 4, 2, 16, [(255, 60, 60), (255, 230, 120)], 35, 0.7, 0)
                self.score += 150
                self.saucer, s[1] = None, -10
        self.shots = [s for s in self.shots if s[1] > -2]
        if alive and r.random() < dt * 1.2:
            a = r.choice(alive)
            ax, ay = self._pos(a)
            self.bombs.append([ax + 4, ay + 7])
        for b in self.bombs:
            b[1] += 30 * dt
            if self.cannon_dead <= 0 and abs(b[0] - self.cannon_x) < 4 and b[1] >= self.h - 4:
                self.cannon_dead, b[1] = 1.2, self.h + 5
                self.fx.burst(r, self.cannon_x, self.h - 2, 16, [(60, 255, 120), WHITE, (255, 200, 60)], 30, 0.8, 0)
        self.bombs = [b for b in self.bombs if b[1] < self.h]
        if self.saucer is None and r.random() < dt * 0.08:
            self.saucer = -10.0
        if self.saucer is not None:
            self.saucer += 18 * dt
            if self.saucer > self.w:
                self.saucer = None
        self.fx.step(dt)

    def image(self):
        img = Image.new("RGB", (self.w, self.h))
        d = ImageDraw.Draw(img)
        for a in self.aliens:
            if a["alive"]:
                x, y = self._pos(a)
                paste(img, self.frames[a["row"]][self.anim], x, y)
        if self.saucer is not None:
            paste(img, SAUCER, self.saucer, 0)
        for x, y in self.shots:
            d.line([(round(x), round(y)), (round(x), round(y) + 2)], fill=WHITE)
        for x, y in self.bombs:
            zig = int(y / 2) % 2
            d.point((round(x) + zig, round(y)), fill=(255, 200, 80))
            d.point((round(x) + 1 - zig, round(y) + 1), fill=(255, 200, 80))
        if self.cannon_dead <= 0:
            paste(img, CANNON, self.cannon_x - 4, self.h - 4)
        self.fx.draw(d)
        score = f"{self.score:05d}"
        text(d, score, self.w - FONT_3X5.text_width(score) - 1, 0, WHITE, FONT_3X5)
        if self.banner > 0:
            label = f"WAVE {self.wave}"
            tw = FONT_5X7.text_width(label)
            d.rectangle([(self.w - tw) // 2 - 2, 12, (self.w + tw) // 2 + 1, 20], fill=(0, 0, 0))
            text(d, label, (self.w - tw) // 2, 13, (255, 230, 80), FONT_5X7)
        return img


# -- corner bounce ------------------------------------------------------------------------------

BOUNCE_COLORS = [(255, 60, 60), (60, 200, 255), (255, 220, 40), (120, 255, 120), (230, 90, 255),
                 (255, 140, 30), (255, 255, 255)]


def _badge() -> Image.Image:
    """LED in bold with MATRIX under it: drawn in white, recolored at every wall."""
    tw, sw = FONT_TEXT.text_width("LED"), FONT_3X5.text_width("MATRIX")
    w, h = max(tw, sw) + 2, FONT_TEXT.cap_height + 7
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    text(d, "LED", (w - tw) // 2, -FONT_TEXT.cap_top, 255, FONT_TEXT)   # type: ignore[arg-type]
    text(d, "MATRIX", (w - sw) // 2, FONT_TEXT.cap_height + 2, 255, FONT_3X5)   # type: ignore[arg-type]
    return img


class CornerBounce(Animation):
    """A logo drifting diagonally and bouncing off the edges, changing color at every
    wall. Hitting a corner exactly sets off a full-panel celebration."""

    title = "Corner bounce"
    SPEED = 20.0                     # pixels per second, each way

    def __init__(self, width, height, rng, options):
        super().__init__(width, height, rng, options)
        self.mask = _badge()
        self.max_x, self.max_y = width - self.mask.width, height - self.mask.height
        self.color_n = rng.randrange(len(BOUNCE_COLORS))
        self.party = 0.0
        self.fx = Particles()
        self.moved = 0.0
        # Now and then, start on a path that reaches a corner during this showing.
        if rng.random() < 0.45:
            steps = rng.randint(int(self.SPEED * 5), int(self.SPEED * 12))
            x, y, dx, dy = (self.max_x if rng.random() < 0.5 else 0), (self.max_y if rng.random() < 0.5 else 0), 0, 0
            dx, dy = (1 if x == 0 else -1), (1 if y == 0 else -1)
            for _ in range(steps):                                       # walk back from the corner
                x, y = x + dx, y + dy
                if x <= 0 or x >= self.max_x:
                    dx = -dx
                if y <= 0 or y >= self.max_y:
                    dy = -dy
            self.x, self.y, self.dx, self.dy = x, y, dx, dy
        else:
            self.x, self.y = rng.randrange(1, self.max_x), rng.randrange(1, self.max_y)
            self.dx, self.dy = rng.choice([-1, 1]), rng.choice([-1, 1])

    def step(self, dt):
        super().step(dt)
        self.fx.step(dt)
        if self.party > 0:
            self.party -= dt
            if self.rng.random() < dt * 12:
                self.fx.burst(self.rng, self.rng.uniform(0, self.w), self.rng.uniform(0, self.h), 14,
                              BOUNCE_COLORS, 30, 0.9, 25)
        self.moved += self.SPEED * dt
        while self.moved >= 1:
            self.moved -= 1
            self.x += self.dx
            self.y += self.dy
            hit_x, hit_y = self.x <= 0 or self.x >= self.max_x, self.y <= 0 or self.y >= self.max_y
            if hit_x:
                self.dx = -self.dx
            if hit_y:
                self.dy = -self.dy
            if hit_x or hit_y:
                self.color_n = (self.color_n + 1) % len(BOUNCE_COLORS)
            if hit_x and hit_y:                                            # a corner!
                self.party = 3.0
                self.fx.burst(self.rng, self.x + 15, self.y + 8, 40, BOUNCE_COLORS, 45, 1.2, 20)

    def image(self):
        if self.party > 0:
            bg = hsv(self.t * 0.8, 0.9, 0.25 + 0.15 * math.sin(self.t * 20))
            img = Image.new("RGB", (self.w, self.h), bg)
        else:
            img = Image.new("RGB", (self.w, self.h))
        d = ImageDraw.Draw(img)
        self.fx.draw(d)
        color = hsv(self.t * 2) if self.party > 0 else BOUNCE_COLORS[self.color_n]
        img.paste(color, (round(self.x), round(self.y)), self.mask)
        if self.party > 0 and self.w >= 128:
            label = "CORNER!"
            tw = FONT_TEXT.text_width(label)
            for k, x in enumerate((self.w // 4 - tw // 2, 3 * self.w // 4 - tw // 2)):
                text(d, label, x, 9, hsv(self.t * 1.5 + k * 0.5), FONT_TEXT)
        return img
