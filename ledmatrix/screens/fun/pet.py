"""The dog: a pixel dog (or cat) that comes by between screens and does something
different each time, depending on the time of day: chases a ball, leaps for a frisbee,
trees a squirrel, has a snack at mealtimes, fetches the newspaper in the morning, and
sleeps at night. It scrolls along with the ticker; it never stops it.

From the web page's Play page you can pick its next trick (ball, frisbee, squirrel,
treat): it comes on right away and does it. The request waits in state/pet.json next
to config.toml (git never uploads it).
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw

from ...canvas import Frame
from ...config import ROOT
from ...fonts import FONT_3X5, FONT_5X7
from ..base import AnimatedScreen
from .sprites import Particles, flip, paste, scale, sprite, text

STATE_PATH = ROOT / "state" / "pet.json"
_lock = threading.Lock()
TRICKS = ("ball", "frisbee", "squirrel", "treat")
REQUEST_FOR = 300.0           # seconds a trick picked on the Play page waits to be done


# -- what the Play page asks for ---------------------------------------------------------------

def _read() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    tmp.replace(STATE_PATH)


def request(trick: str) -> None:
    """The next time the dog comes by, it does this (ball, frisbee, squirrel, treat)."""
    if trick not in TRICKS:
        raise ValueError("unknown trick")
    with _lock:
        state = _read()
        state["request"], state["at"] = trick, time.time()
        state.setdefault("counts", {})[trick] = state.get("counts", {}).get(trick, 0) + 1
        _write(state)


def take_request() -> str:
    """The trick someone picked on the Play page (once), or ""."""
    with _lock:
        state = _read()
        trick = state.get("request", "")
        if not trick or time.time() - state.get("at", 0) > REQUEST_FOR:
            return ""
        state["request"] = ""
        _write(state)
        return trick


def summary(cfg_pet: dict | None = None) -> dict:
    cfg_pet = cfg_pet or {}
    state = _read()
    return {"name": cfg_pet.get("name") or "Pixel", "kind": cfg_pet.get("kind", "dog"),
            "waiting": state.get("request", "") if time.time() - state.get("at", 0) <= REQUEST_FOR else "",
            "asleep": asleep(cfg_pet), "counts": state.get("counts", {})}


def asleep(cfg_pet: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now()
    bed, wake = _clock(cfg_pet.get("bedtime", "21:30")), _clock(cfg_pet.get("wake_up", "07:00"))
    h = now.hour + now.minute / 60
    return (h >= bed or h < wake) if bed > wake else bed <= h < wake


def _clock(value: str) -> float:
    try:
        hh, _, mm = str(value).partition(":")
        return int(hh) + int(mm or 0) / 60
    except ValueError:
        return 0.0


# -- pixel art ---------------------------------------------------------------------------------

def _double(img: Image.Image) -> Image.Image:
    return img.resize((img.width * 2, img.height * 2), Image.NEAREST)


def _pet_art(kind: str) -> dict[str, Image.Image]:
    """Right-facing poses, twice the drawn size (24 x 16)."""
    if kind == "cat":
        pal = {"b": (230, 140, 50), "d": (170, 90, 30), "w": (255, 240, 220), "e": (60, 220, 90),
               "n": (255, 120, 150)}
        head = ["........d.d.", ".......bbbbb", "t......bebeb", "t......bbnbb"]
        body = ["tbbbbbbbbbb.", ".bbbbbbbbb.."]
    else:
        pal = {"b": (200, 140, 80), "d": (120, 75, 35), "w": (255, 240, 220), "e": (30, 30, 30),
               "n": (40, 30, 30)}
        head = [".......dd...", ".......bbbb.", "t......bebbn", ".t.....bbbb."]
        body = [".tbbbbbbbbd.", "..bbbbbbbb.."]
    rows = {
        "walk1": head + body + ["..b.b..b.b..", ".b...b..b.b."],
        "walk2": head + body + ["...bb...bb..", "...b....b..."],
        "sit": head + [".tbbbbbbb...", "..bbbbbbbb..", "..bb.bbbbb..", "..bb..b.b..."],
        "eat": ["............", ".......dd...", "t......bbbb.", ".tbbbbbbbebb", "..bbbbbbbbbn",
                "..bbbbbbbb..", "..b.b..b.b..", "..b.b..b.b.."],
        "sleep": ["............", "............", "............", "............", ".......dd...",
                  "..bbbbbbbbb.", "tbbbbbbbbbbb", "dbbbbbbbbbbb"],
        "jump": head + [".tbbbbbbbbd.", "..bbbbbbbb..", ".b........b.", "b..........b"],
    }
    return {name: _double(sprite(r, pal)) for name, r in rows.items()}


BALL = sprite([".gg.", "gggg", "gggg", ".gg."], {"g": (190, 255, 40)})
FRISBEE = sprite([".rrrrr.", "rrwwwrr", ".rrrrr."], {"r": (255, 50, 50), "w": (255, 150, 150)})
PAPER = sprite(["wwwwwww", "wgwgwgw", "wwwwwww"], {"w": (235, 235, 235), "g": (150, 150, 150)})
SQUIRREL = [sprite(["....tt", "...ttt", "bb.tt.", "bbbbt.", "b..b.."], {"b": (160, 100, 50), "t": (200, 140, 80)}),
            sprite(["....tt", "...ttt", "bb.tt.", "bbbbt.", ".b..b."], {"b": (160, 100, 50), "t": (200, 140, 80)})]
SQUIRREL_UP = sprite([".b.", "bbb", "bbt", "bbt", "btt", ".tt"], {"b": (160, 100, 50), "t": (200, 140, 80)})
BOWL = _double(sprite(["bbbbbbb", ".bbbbb."], {"b": (60, 120, 255)}))
FOOD = _double(sprite(["..fff..", ".fffff."], {"f": (160, 90, 40)}))
BED = sprite(["..rrrrrrrrrrrrrrrrrrrr..", ".rrooooooooooooooooooorr.", "rrrrrrrrrrrrrrrrrrrrrrrr"],
             {"r": (150, 40, 60), "o": (200, 80, 100)})
HEART = sprite([".r.r.", "rrrrr", "rrrrr", ".rrr.", "..r.."], {"r": (255, 60, 90)})
BUTTERFLY = [sprite(["y.y", ".k.", "y.y"], {"y": (255, 200, 40), "k": (80, 60, 30)}),
             sprite([".y.", "yky", ".y."], {"y": (255, 200, 40), "k": (80, 60, 30)})]
FLOOR = 31                    # the bottom row: paws and props stand on it
DOG_H = 16


class PetScreen(AnimatedScreen):
    fun = True
    between = True
    holds = False
    fps = 24.0

    def __init__(self, cfg_pet: dict):
        super().__init__()
        self.cfg_pet = dict(cfg_pet)
        self.kind = self.cfg_pet.get("kind", "dog")
        self.art = _pet_art(self.kind)
        self.between_every = max(1, int(self.cfg_pet.get("every", 3)))
        self.rng = random.Random()
        self.turn = self.rng.randrange(20)
        self.last_snack = 0.0
        self.trick = "ball"

    # -- picking what to do ------------------------------------------------------------------

    def _pick(self) -> str:
        asked = take_request()
        if asked:
            return asked
        if asleep(self.cfg_pet):
            return "sleep"
        now = datetime.now()
        h = now.hour + now.minute / 60
        if any(a <= h < b for a, b in ((7, 8.5), (12, 13), (17.5, 18.5))) and time.time() - self.last_snack > 3600:
            return "treat"
        if h < 9.5 and self.rng.random() < 0.5:
            return "newspaper"
        self.turn += 1
        return ["ball", "frisbee", "squirrel", "butterfly", "ball", "frisbee", "squirrel", "treat"][self.turn % 8]

    def start(self) -> None:
        self.trick = self._pick()
        if self.trick == "treat":
            self.last_snack = time.time()
        w = self.panel_width
        self.t = 0.0
        self.x, self.y, self.vy = 18.0, float(FLOOR + 1 - DOG_H), 0.0
        self.face = 1
        self.pose = "sit"
        self.phase = 0
        self.phase_t = 0.0
        self.carry = None             # what's in its mouth
        self.item: list[float] | None = None       # [x, y, vx, vy] of a ball or frisbee
        self.bubble, self.bubble_t = "", 0.0
        self.hearts: list[list[float]] = []
        self.fx = Particles()
        self.tree_x = round(w * 0.72)
        self.bowl_x = round(w * 0.45)
        self.paper_x = round(w * 0.5)
        self.squirrel = [60.0, float(FLOOR - 4), 0.0]                 # x, y, climbing?
        self.flutter = [90.0, 14.0]

    # -- every frame ---------------------------------------------------------------------------

    def _stage(self) -> tuple[float, float]:
        """The part of this strip that's on the panel right now (strip coordinates)."""
        w = self.panel_width
        return max(0.0, -self.at_x), min(float(w), float(w - self.at_x))

    def _say(self, words: str, seconds: float = 1.6):
        self.bubble, self.bubble_t = words, seconds

    def _move_to(self, target: float, speed: float, dt: float) -> bool:
        """Walk or run toward target. True when there."""
        gap = target - self.x
        if abs(gap) < 1.0:
            return True
        step = max(-speed * dt, min(speed * dt, gap))
        self.x += step
        self.face = 1 if step > 0 else -1
        self.pose = "walk" if speed < 40 else "run"
        return False

    def render(self, dt: float) -> Frame:
        self.t += dt
        self.phase_t += dt
        self.bubble_t = max(0.0, self.bubble_t - dt)
        lo, hi = self._stage()
        getattr(self, f"_{self.trick}")(dt, lo, hi)
        # never wander off the panel while it's showing
        self.x = max(lo + 2 if hi - lo > 40 else self.x, min(self.x, hi - 26 if hi - lo > 40 else self.x))
        if self.y < FLOOR + 1 - DOG_H or self.vy:                    # in the air
            self.vy += 260 * dt
            self.y += self.vy * dt
            if self.y >= FLOOR + 1 - DOG_H:
                self.y, self.vy = float(FLOOR + 1 - DOG_H), 0.0
        for h in self.hearts:
            h[1] -= dt * 7
            h[2] -= dt
        self.hearts = [h for h in self.hearts if h[2] > 0]
        self.fx.step(dt)
        return Frame(self.width, 32, self._draw().tobytes())

    def _next(self):
        self.phase += 1
        self.phase_t = 0.0

    def _wander(self, dt, lo, hi):
        """After the trick: trot along so it stays in view, sitting now and then."""
        if self.x < lo + 20:
            self._move_to(lo + 40, 30, dt)
        elif self.phase_t % 5 < 3:
            self.pose = "sit"
        else:
            self._move_to(self.x + 10, 14, dt)

    # -- the tricks (each a few phases; lo-hi is the part of the strip on the panel) ----------------

    def _ball(self, dt, lo, hi):
        if self.phase == 0:                                     # waiting, then a ball comes in
            self.pose = "sit"
            if hi - lo > 150 or self.phase_t > 4:
                self.item = [hi - 4, 6.0, -75.0, -25.0]
                self._say("!", 0.8)
                self._next()
        elif self.phase == 1:                                   # chase it
            b = self.item
            b[3] += 140 * dt
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            if b[1] >= FLOOR - 3:
                b[1], b[3], b[2] = FLOOR - 3.0, -abs(b[3]) * 0.55, b[2] * 0.85
            self._move_to(b[0] - (20 if self.face > 0 else -2), 70, dt)
            if abs(b[0] - (self.x + (22 if self.face > 0 else 0))) < 8 and b[1] > FLOOR - 12:
                self.item, self.carry = None, BALL
                self.fx.burst(self.rng, b[0], b[1], 8, [(255, 255, 140), (190, 255, 40)], 25, 0.5, 20)
                self._say("GOT IT!", 1.5)
                self._next()
            elif self.phase_t > 7:
                self.item = None
                self._next()
        elif self.phase == 2:                                   # proud
            self.pose = "sit"
            if self.rng.random() < dt * 3:
                self.hearts.append([self.x + 12, 10.0, 1.2])
            if self.phase_t > 3:
                self._next()
        else:
            self._wander(dt, lo, hi)

    def _frisbee(self, dt, lo, hi):
        if self.phase == 0:
            self.pose = "sit"
            if hi - lo > 170 or self.phase_t > 4:
                self.item = [hi - 4, 4.0, -55.0, 0.0]
                self._next()
        elif self.phase == 1:
            f = self.item
            f[0] += f[2] * dt
            f[1] = 4 + 6 * min(1.0, self.phase_t / 3) + math.sin(self.phase_t * 3) * 1.2
            head = self.x + (20 if self.face > 0 else 4)
            on_ground = self.vy == 0 and self.y >= FLOOR + 1 - DOG_H
            if abs(f[0] - head) < 22 and on_ground:              # leap!
                self.vy = -120.0
                self.pose = "jump"
                self._say("HUP!", 0.8)
            elif on_ground:
                self._move_to(f[0] + 10, 65, dt)
            if abs(f[0] - head) < 6 and self.y < FLOOR + 1 - DOG_H - 6:
                self.item, self.carry = None, FRISBEE
                self.fx.burst(self.rng, f[0], f[1], 12, [(255, 80, 80), (255, 255, 255)], 30, 0.6, 25)
                self._next()
            elif f[0] < lo - 10 or self.phase_t > 8:
                self.item = None
                self._next()
        elif self.phase == 2:
            if self.vy == 0:
                self.pose = "sit"
                if self.rng.random() < dt * 3:
                    self.hearts.append([self.x + 12, 10.0, 1.2])
            if self.phase_t > 3:
                self._next()
        else:
            self._wander(dt, lo, hi)

    def _squirrel(self, dt, lo, hi):
        sq = self.squirrel
        if self.phase == 0:                                     # it's nibbling; the dog spots it
            self.pose = "sit"
            if hi > self.tree_x + 12 or self.phase_t > 6:
                self._say("!!", 0.8)
                self._next()
        elif self.phase == 1:                                   # the chase: up the tree it goes
            if sq[0] < self.tree_x:
                sq[0] = min(self.tree_x + 1.0, sq[0] + 75 * dt)
            else:
                sq[2] = 1.0
                sq[1] = max(9.0, sq[1] - 30 * dt)
            if self._move_to(self.tree_x - 24, 65, dt):
                self._next()
        elif self.phase == 2:                                   # barking and jumping at the trunk
            self.face = 1
            if self.vy == 0 and self.phase_t % 0.9 < dt:
                self.vy = -80.0
                self._say("WOOF!" if self.kind != "cat" else "MRRAW!", 0.7)
            self.pose = "jump" if self.vy else "sit"
            sq[1] = 9.0 + (2 if int(self.phase_t * 2) % 2 else 0)
            if self.phase_t > 5:
                self._next()
        else:
            self.pose = "sit"
            self.face = 1

    def _butterfly(self, dt, lo, hi):
        b = self.flutter
        b[0] += math.sin(self.t * 0.9) * 25 * dt + 10 * dt
        b[1] = 10 + math.sin(self.t * 2.3) * 5
        b[0] = max(lo + 10, min(hi - 10, b[0])) if hi - lo > 60 else b[0]
        if self.vy == 0 and self.rng.random() < dt * 0.9 and abs(b[0] - self.x - 14) < 25:
            self.vy = -90.0
        self.pose = "jump" if self.vy else ("walk" if abs(b[0] - 14 - self.x) > 6 else "sit")
        if self.vy == 0:
            self._move_to(b[0] - 14, 35, dt)

    def _treat(self, dt, lo, hi):
        if self.phase == 0:
            self.pose = "sit"
            if hi > self.bowl_x + 20 or self.phase_t > 4:
                self._next()
        elif self.phase == 1:
            if self._move_to(self.bowl_x - 16, 35, dt):
                self.face = 1
                self._next()
        elif self.phase == 2:                                   # munch munch
            self.pose = "eat" if int(self.phase_t * 4) % 2 else "sit"
            if self.rng.random() < dt * 6:
                self.fx.add(self.bowl_x + self.rng.uniform(2, 12), FLOOR - 6, self.rng.uniform(-10, 10),
                            -self.rng.uniform(10, 25), 0.5, (170, 100, 50), 80)
            if self.phase_t > 4.5:
                self._say("YUM!", 1.5)
                self._next()
        elif self.phase == 3:
            self.pose = "sit"
            if self.rng.random() < dt * 3:
                self.hearts.append([self.x + 12, 10.0, 1.2])
            if self.phase_t > 3:
                self._next()
        else:
            self._wander(dt, lo, hi)

    def _newspaper(self, dt, lo, hi):
        if self.phase == 0:
            self.pose = "sit"
            if hi > self.paper_x + 20 or self.phase_t > 4:
                self._next()
        elif self.phase == 1:
            if self._move_to(self.paper_x - 20, 40, dt):
                self.carry = PAPER
                self._say("MORNING!", 1.6)
                self._next()
        else:
            self._wander(dt, lo, hi)

    def _sleep(self, dt, lo, hi):
        self.pose = "sleep"
        self.x = 40.0

    # -- drawing ------------------------------------------------------------------------------

    def _draw(self) -> Image.Image:
        w = self.panel_width
        img = Image.new("RGB", (self.width, 32))
        d = ImageDraw.Draw(img)
        trick = self.trick
        if trick == "squirrel":                                 # the tree
            tx = self.tree_x
            d.rectangle([tx, 12, tx + 3, FLOOR], fill=(110, 70, 35))
            d.ellipse([tx - 9, 0, tx + 12, 17], fill=(30, 120, 45))
            d.ellipse([tx - 5, 2, tx + 4, 10], fill=(45, 150, 60))
            sq = self.squirrel
            if sq[2]:
                paste(img, SQUIRREL_UP, sq[0] + 3, sq[1])
            elif self.phase >= 1 or int(self.t * 2) % 3:
                paste(img, SQUIRREL[int(self.t * 8) % 2] if self.phase == 1 else SQUIRREL[0], sq[0], sq[1])
        if trick == "treat":
            paste(img, BOWL, self.bowl_x, FLOOR - 3)
            if self.phase < 3:
                paste(img, FOOD, self.bowl_x, FLOOR - 7)
        if trick == "newspaper" and self.carry is None:
            paste(img, PAPER, self.paper_x, FLOOR - 2)
        if trick == "sleep":
            paste(img, BED, 34, FLOOR - 2)
            d.ellipse([80, 2, 86, 8], fill=(235, 230, 200))
            d.ellipse([82, 1, 88, 7], fill=(0, 0, 0))
            for k in range(3):
                phase = (self.t * 0.5 + k / 3) % 1
                text(d, "Z" if k % 2 else "z", round(self.x + 22 + phase * 8), round(12 - phase * 10),
                     scale((160, 180, 255), 1 - phase), FONT_5X7)
        if trick == "butterfly":
            paste(img, BUTTERFLY[int(self.t * 6) % 2], self.flutter[0], self.flutter[1])
        pose = self.pose
        if pose in ("walk", "run"):
            pose = "walk1" if int(self.t * (14 if self.pose == "run" else 7)) % 2 else "walk2"
        spr = self.art[pose]
        spr = spr if self.face > 0 else flip(spr)
        paste(img, spr, self.x, self.y - (2 if pose == "sleep" else 0))
        if self.carry is not None:
            mouth = self.x + (spr.width - 3 if self.face > 0 else -self.carry.width + 3)
            paste(img, self.carry, mouth, self.y + 7)
        if self.item is not None:
            paste(img, BALL if trick == "ball" else FRISBEE, self.item[0], self.item[1])
        for x, y, life in self.hearts:
            paste(img, HEART, x, y)
        self.fx.draw(d)
        if self.bubble_t > 0 and self.bubble:
            tw = FONT_3X5.text_width(self.bubble)
            bx = round(self.x) + (24 if self.face > 0 else -tw - 4)
            bx = max(0, min(w - tw - 4, bx))
            d.rectangle([bx, 2, bx + tw + 3, 9], fill=(245, 245, 245))
            text(d, self.bubble, bx + 2, 3, (20, 20, 20), FONT_3X5)
        return img
