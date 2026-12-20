"""Pixel horse (or rubber duck) race: six lanes, each a color and a number.

When it comes on, everyone has a few seconds to pick a color or number, then the gun
goes and they race across the panel. The winner is random every time: each runner
surges and fades at random, with the odd stumble. Start one right away from the web
page's Play page.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw

from ...canvas import Frame
from ...fonts import FONT_3X5, FONT_5X7, FONT_TEXT
from ..base import AnimatedScreen
from .sprites import Particles, mix, paste, scale, sprite, text

LANES = [("RED", (255, 45, 45)), ("ORANGE", (255, 140, 0)), ("YELLOW", (255, 225, 40)),
         ("GREEN", (40, 220, 70)), ("BLUE", (50, 130, 255)), ("PURPLE", (200, 80, 255))]
LANE_H = 5
TOP = 1

_HORSE = [
    ["....jj....", "...jjj..hh", "mhhhhhhhhh", ".hhhhhhh..", ".h.h.h.h..", "h......h.."],
    ["....jj....", "...jjj..hh", "mhhhhhhhhh", ".hhhhhhh..", "..hh..hh..", "..h....h.."],
    ["....jj....", "...jjj..hh", "mhhhhhhhhh", ".hhhhhhh..", ".h..hh..h.", "h..h..h..."],
]
_DUCK = [
    ["....yy..", "...yyyyo", "y.yyjjy.", "yyyyyyy.", ".yyyyy.."],
    ["....yy..", "...yyyyo", "yyyyjjy.", ".yyyyyy.", "..yyyy.."],
]
WIN_SECONDS = 7.0


def _runner_frames(animal: str, color) -> list[Image.Image]:
    if animal == "ducks":
        return [sprite(f, {"y": (255, 220, 40), "o": (255, 120, 0), "j": color}) for f in _DUCK]
    body = scale(color, 0.85)
    return [sprite(f, {"j": (255, 255, 255), "h": body, "m": scale(color, 0.45)}) for f in _HORSE]


class RaceScreen(AnimatedScreen):
    fun = True
    fps = 30.0

    def __init__(self, animal: str = "horses", pick_seconds: float = 10.0):
        super().__init__()
        self.animal_setting = animal if animal in ("horses", "ducks", "both") else "horses"
        self.pick_seconds = max(3.0, float(pick_seconds))
        self.rng = random.Random()
        self.races = 0
        self.restart = False
        self.phase = "pick"

    def start(self) -> None:
        self.races += 1
        if self.animal_setting == "both":
            self.animal = "ducks" if self.races % 2 == 0 else "horses"
        else:
            self.animal = self.animal_setting
        self.frames = [_runner_frames(self.animal, c) for _, c in LANES]
        self.phase, self.clock = "pick", 0.0
        self.x = [0.0] * 6
        self.speed = [0.0] * 6
        self.target = [1.0] * 6
        self.change = [0.0] * 6
        self.stumble = [0.0] * 6
        self.finish_order: list[int] = []
        self.fx = Particles()
        self.flash = 0.0
        self.t = 0.0

    def keep_holding(self, elapsed: float) -> bool:
        return self.phase != "done"

    # -- the race -------------------------------------------------------------------------

    def _track(self) -> tuple[int, int]:
        return 12, self.panel_width - 12          # start and finish lines

    def render(self, dt: float) -> Frame:
        if self.restart:
            self.restart = False
            self.start()
        self.t += dt
        self.clock += dt
        start_x, finish_x = self._track()
        length = finish_x - start_x
        r = self.rng
        if self.phase == "pick" and self.clock >= self.pick_seconds:
            self.phase, self.clock = "go", 0.0
            base = length / r.uniform(8.5, 11.0)
            self.speed = [base * r.uniform(0.9, 1.1) for _ in range(6)]
            self.base = base
        elif self.phase == "go" and self.clock >= 1.0:
            self.phase, self.clock = "race", 0.0
        if self.phase in ("go", "race"):
            for i in range(6):
                self.change[i] -= dt
                if self.change[i] <= 0:                        # a new burst of speed, or a fade
                    self.change[i] = r.uniform(0.4, 1.4)
                    self.target[i] = r.uniform(0.7, 1.35)
                    if r.random() < 0.04:
                        self.stumble[i] = 0.5
                self.stumble[i] = max(0.0, self.stumble[i] - dt)
                want = self.base * self.target[i] * (0.35 if self.stumble[i] > 0 else 1.0)
                self.speed[i] += (want - self.speed[i]) * min(1.0, dt * 2.5)
                if self.phase == "race" and i not in self.finish_order:
                    self.x[i] += self.speed[i] * dt
                    if self.x[i] >= length:
                        self.finish_order.append(i)
                        if len(self.finish_order) == 1:
                            self.flash = 0.18
                            self.win_at = self.clock
                elif i in self.finish_order:
                    self.x[i] += self.speed[i] * dt * 0.4        # easing up past the line
            if self.finish_order and (len(self.finish_order) == 6 or self.clock - self.win_at > 3.0):
                for i in range(6):
                    if i not in self.finish_order:
                        self.finish_order.append(i)
                self.phase, self.clock = "won", 0.0
        elif self.phase == "won":
            if r.random() < dt * 10:
                self.fx.burst(r, r.uniform(0, self.panel_width), r.uniform(2, 28), 14,
                              [c for _, c in LANES] + [(255, 255, 255)], 30, 0.9, 25)
            if self.clock >= WIN_SECONDS:
                self.phase = "done"
        self.flash = max(0.0, self.flash - dt)
        self.fx.step(dt)
        return Frame(self.panel_width, 32, self._draw().tobytes())

    # -- drawing ----------------------------------------------------------------------------

    def _draw(self) -> Image.Image:
        w = self.panel_width
        start_x, finish_x = self._track()
        ducks = self.animal == "ducks"
        img = Image.new("RGB", (w, 32), (0, 20, 50) if ducks else (6, 22, 6))
        d = ImageDraw.Draw(img)
        for i in range(6):
            y = TOP + i * LANE_H
            if ducks:
                d.rectangle([0, y, w - 1, y + LANE_H - 1], fill=(0, 35, 80) if i % 2 else (0, 28, 70))
                for x in range(int(self.t * 6 + i * 3) % 6, w, 6):
                    d.point((x, y + LANE_H - 1), fill=(60, 120, 200))
            else:
                d.rectangle([0, y, w - 1, y + LANE_H - 1], fill=(14, 42, 14) if i % 2 else (10, 34, 10))
            text(d, str(i + 1), 1, y, LANES[i][1], FONT_3X5)
        d.line([(start_x - 1, TOP), (start_x - 1, TOP + 6 * LANE_H - 1)], fill=(220, 220, 220))
        for y in range(TOP, TOP + 6 * LANE_H):                       # checkered finish
            d.point((finish_x + (y % 2), y), fill=(255, 255, 255))
            d.point((finish_x + 1 - (y % 2), y), fill=(30, 30, 30))
        leader = max(range(6), key=lambda i: self.x[i]) if self.phase == "race" else -1
        for i in range(6):
            frames = self.frames[i]
            moving = self.phase in ("race", "won")
            n = int(self.t * (12 if not ducks else 4) + i) % len(frames) if moving else 0
            spr = frames[n]
            bob = round(math.sin(self.t * 5 + i) * 0.6) if ducks else 0
            x = start_x - spr.width + self.x[i]
            y = TOP + i * LANE_H + LANE_H - spr.height + bob
            paste(img, spr, x, y)
            if i == leader and int(self.t * 4) % 2 == 0:
                d.point((round(x) + spr.width + 1, TOP + i * LANE_H + 2), fill=(255, 255, 255))
        if self.flash > 0:
            img.paste((255, 255, 255), (0, 0, w, 32))
        if self.phase in ("pick", "go"):
            self._banner(img, d)
        elif self.phase in ("won", "done"):
            self._winner(img, d)
        self.fx.draw(d)
        return img

    def _box(self, d, w: int, x0: int | None = None, x1: int | None = None):
        x0 = 24 if x0 is None else x0
        x1 = w - 24 if x1 is None else x1
        d.rectangle([x0, 4, x1, 27], fill=(0, 0, 0))
        d.rectangle([x0, 4, x1, 27], outline=(255, 220, 60))
        return x0, x1

    def _banner(self, img, d):
        w = self.panel_width
        noun = "DUCK" if self.animal == "ducks" else "HORSE"
        if self.phase == "go":
            line1, line2, color = "AND THEY'RE OFF!", "", (255, 230, 60)
        else:
            left = max(0, math.ceil(self.pick_seconds - self.clock))
            line1, line2, color = f"PICK YOUR {noun}!", f"STARTS IN {left}", (255, 255, 255)
        if w < 128:
            x0, x1 = self._box(d, w, 14, w - 4)
            text(d, str(max(0, math.ceil(self.pick_seconds - self.clock))) if self.phase == "pick" else "GO!",
                 x0 + 4, 12, (255, 230, 60), FONT_5X7)
            return
        x0, x1 = self._box(d, w)
        tw = FONT_5X7.text_width(line1)
        text(d, line1, (x0 + x1 - tw) // 2, 8 if line2 else 12, color, FONT_5X7)
        if line2:
            tw = FONT_5X7.text_width(line2)
            text(d, line2, (x0 + x1 - tw) // 2, 17, (255, 220, 60), FONT_5X7)

    def _winner(self, img, d):
        w = self.panel_width
        win = self.finish_order[0]
        name, color = LANES[win]
        line1 = f"#{win + 1} {name} WINS!"
        tw = FONT_TEXT.text_width(line1)
        if w < tw + 12:
            line1 = f"#{win + 1} WINS!"
            tw = FONT_TEXT.text_width(line1)
        rest = "  ".join(f"{p} #{i + 1}" for p, i in zip(("2ND", "3RD"), self.finish_order[1:3]))
        x0, x1 = self._box(d, w, max(2, (w - tw) // 2 - 8), min(w - 3, (w + tw) // 2 + 8))
        glow = mix(color, (255, 255, 255), 0.25 + 0.25 * math.sin(self.t * 8))
        text(d, line1, (w - tw) // 2, 6 - FONT_TEXT.cap_top, glow, FONT_TEXT)
        if rest and w >= 160:
            rw = FONT_3X5.text_width(rest)
            text(d, rest, (w - rw) // 2, 20, scale((255, 255, 255), 0.8), FONT_3X5)
