"""Pixel horse (or rubber duck) race: 4 lanes by default (up to 6), each a color and a
number.

When it comes on it waits at the starting gate until it's fully on the panel, then
everyone has a few seconds to pick a color or number, then the gun goes and they race
across the panel. The winner is random every time: each runner
surges and fades at random, with the odd stumble. Start one right away from the web
page's Play page.

Everything it draws is prepared when it's made (the track, the runners, the words);
a race just moves the runners along, so it's light work even on a Raspberry Pi 3.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw

from ...canvas import Frame
from ...fonts import FONT_3X5, FONT_5X7, FONT_TEXT
from ..base import AnimatedScreen
from .sprites import Particles, mix, paste, scale, sprite, text

# In lane order: 4 runners use the first four, 5 add purple, 6 add orange.
LANES = [("RED", (255, 45, 45)), ("YELLOW", (255, 225, 40)), ("GREEN", (40, 220, 70)),
         ("BLUE", (50, 130, 255)), ("PURPLE", (200, 80, 255)), ("ORANGE", (255, 140, 0))]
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
GO_SECONDS = 1.0
START, FINISH_MARGIN = 17, 12


def _runner_frames(animal: str, color) -> list[Image.Image]:
    if animal == "ducks":
        return [sprite(f, {"y": (255, 220, 40), "o": (255, 120, 0), "j": color}) for f in _DUCK]
    return [sprite(f, {"j": (255, 255, 255), "h": scale(color, 0.85), "m": scale(color, 0.45)})
            for f in _HORSE]


def _words(line: str, color, font) -> Image.Image:
    """A line of text as a picture (drawn once, pasted every frame)."""
    w = max(1, font.text_width(line))
    img = Image.new("RGBA", (w, font.height), (0, 0, 0, 0))
    text(ImageDraw.Draw(img), line, 0, 0, color + (255,), font)
    return img


class RaceScreen(AnimatedScreen):
    fun = True
    fps = 20.0

    def __init__(self, animal: str = "horses", pick_seconds: float = 10.0, runners: int = 4):
        super().__init__()
        self.animal_setting = animal if animal in ("horses", "ducks", "both") else "horses"
        self.pick_seconds = max(3.0, float(pick_seconds))
        self.n = max(2, min(6, int(runners)))
        self.lane_h = 7 if self.n <= 4 else (6 if self.n == 5 else 5)
        self.top = (32 - self.n * self.lane_h) // 2
        self.rng = random.Random()
        self.races = 0
        self.restart = False
        self.phase = "pick"
        self.animal = "horses"
        # Everything that doesn't change, made now.
        self.sprites = {kind: [_runner_frames(kind, c) for _, c in LANES[:self.n]] for kind in ("horses", "ducks")}
        self._tracks: dict[tuple[str, int], Image.Image] = {}
        self._text: dict[tuple, Image.Image] = {}
        self._reset()

    # -- the race ----------------------------------------------------------------------------

    def _reset(self) -> None:
        self.phase, self.clock, self.t = "pick", 0.0, 0.0
        self.x = [0.0] * self.n
        self.pace = [0.0] * self.n
        self.target = [1.0] * self.n
        self.change = [0.0] * self.n
        self.stumble = [0.0] * self.n
        self.finish_order: list[int] = []
        self.win_at = 0.0
        self.base = 1.0
        self.flash = 0.0
        self.fx = Particles()

    def start(self) -> None:
        self.races += 1
        if self.animal_setting == "both":
            self.animal = "ducks" if self.races % 2 == 0 else "horses"
        else:
            self.animal = self.animal_setting
        self._reset()

    def keep_holding(self, elapsed: float) -> bool:
        return self.phase != "done"

    def render(self, dt: float) -> Frame:
        if self.restart:                         # "Start a race now" on the Play page
            self.restart = False
            self.start()
        self.t += dt
        # Frozen at the starting gate while it scrolls in: the countdown starts once the
        # whole track is on the panel (and the ticker has stopped on it).
        if not (self.phase == "pick" and self.at_x != 0):
            self.clock += dt
        length = self.panel_width - START - FINISH_MARGIN
        r = self.rng
        if self.phase == "pick" and self.clock >= self.pick_seconds:
            self.phase, self.clock = "go", 0.0
            self.base = length / r.uniform(8.5, 11.0)
            self.pace = [self.base * r.uniform(0.9, 1.1) for _ in range(self.n)]
        elif self.phase == "go" and self.clock >= GO_SECONDS:
            self.phase, self.clock = "race", 0.0
        if self.phase in ("go", "race"):
            self._run(dt, length)
        elif self.phase == "won":
            if r.random() < dt * 8:
                self.fx.burst(r, r.uniform(0, self.panel_width), r.uniform(2, 28), 12,
                              [c for _, c in LANES[:self.n]] + [(255, 255, 255)], 30, 0.9, 25)
            if self.clock >= WIN_SECONDS:
                self.phase = "done"
        self.flash = max(0.0, self.flash - dt)
        self.fx.step(dt)
        return Frame(self.panel_width, 32, self._draw().tobytes())

    def _run(self, dt: float, length: float) -> None:
        r = self.rng
        for i in range(self.n):
            self.change[i] -= dt
            if self.change[i] <= 0:                          # a new burst of speed, or a fade
                self.change[i] = r.uniform(0.4, 1.4)
                self.target[i] = r.uniform(0.7, 1.35)
                if r.random() < 0.04:
                    self.stumble[i] = 0.5
            self.stumble[i] = max(0.0, self.stumble[i] - dt)
            want = self.base * self.target[i] * (0.35 if self.stumble[i] > 0 else 1.0)
            self.pace[i] += (want - self.pace[i]) * min(1.0, dt * 2.5)
            if self.phase != "race":
                continue
            if i in self.finish_order:
                self.x[i] += self.pace[i] * dt * 0.4            # easing up past the line
            else:
                self.x[i] += self.pace[i] * dt
                if self.x[i] >= length:
                    self.finish_order.append(i)
                    if len(self.finish_order) == 1:
                        self.flash, self.win_at = 0.12, self.clock
        if self.finish_order and (len(self.finish_order) == self.n or self.clock - self.win_at > 3.0):
            self.finish_order += [i for i in range(self.n) if i not in self.finish_order]
            self.phase, self.clock = "won", 0.0

    # -- drawing --------------------------------------------------------------------------------

    def _track(self) -> Image.Image:
        """The lanes, numbers, start and finish lines (made once per animal and width)."""
        key = (self.animal, self.panel_width)
        if key not in self._tracks:
            w, ducks = self.panel_width, self.animal == "ducks"
            img = Image.new("RGB", (w, 32), (0, 20, 50) if ducks else (6, 22, 6))
            d = ImageDraw.Draw(img)
            for i in range(self.n):
                y = self.top + i * self.lane_h
                shade = (0, 35, 80) if ducks and i % 2 else (0, 28, 70) if ducks else \
                        (14, 42, 14) if i % 2 else (10, 34, 10)
                d.rectangle([0, y, w - 1, y + self.lane_h - 1], fill=shade)
                text(d, str(i + 1), 2, y + (self.lane_h - 5) // 2, LANES[i][1], FONT_3X5)
            bottom = self.top + self.n * self.lane_h - 1
            d.line([(START - 2, self.top), (START - 2, bottom)], fill=(200, 200, 200))
            fx = w - FINISH_MARGIN
            for y in range(self.top, bottom + 1):                # checkered finish line
                d.point((fx + (y % 2), y), fill=(255, 255, 255))
                d.point((fx + 1 - (y % 2), y), fill=(40, 40, 40))
            self._tracks[key] = img
        return self._tracks[key]

    def _word(self, line: str, color, font=FONT_5X7) -> Image.Image:
        key = (line, color, font.height)
        if key not in self._text:
            if len(self._text) > 80:
                self._text.clear()
            self._text[key] = _words(line, color, font)
        return self._text[key]

    def _draw(self) -> Image.Image:
        w = self.panel_width
        img = self._track().copy()
        d = ImageDraw.Draw(img)
        ducks = self.animal == "ducks"
        if ducks:                                                # ripples drift along the lanes
            off = int(self.t * 6) % 6
            for i in range(self.n):
                y = self.top + (i + 1) * self.lane_h - 1
                for x in range(off, w, 6):
                    d.point((x, y), fill=(60, 120, 200))
        moving = self.phase in ("race", "won")
        leader = max(range(self.n), key=lambda i: self.x[i]) if self.phase == "race" else -1
        for i in range(self.n):
            frames = self.sprites[self.animal][i]
            n = int(self.t * (12 if not ducks else 4) + i) % len(frames) if moving else 0
            spr = frames[n]
            bob = round(math.sin(self.t * 5 + i) * 0.6) if ducks else 0
            x = START - spr.width + self.x[i]
            y = self.top + i * self.lane_h + (self.lane_h - spr.height) // 2 + bob
            paste(img, spr, x, y)
            if i == leader and int(self.t * 4) % 2 == 0:
                d.point((round(x) + spr.width + 1, y + 2), fill=(255, 255, 255))
        if self.flash > 0:                                       # photo finish: a quick dim flash
            img.paste((90, 90, 90), (0, 0, w, 32))
        if self.phase in ("pick", "go"):
            self._banner(img, d)
        elif self.phase in ("won", "done"):
            self._winner(img, d)
        self.fx.draw(d)
        return img

    def _box(self, d, x0: int, x1: int) -> None:
        d.rectangle([x0, 4, x1, 27], fill=(0, 0, 0))
        d.rectangle([x0, 4, x1, 27], outline=(255, 220, 60))

    def _banner(self, img, d) -> None:
        w = self.panel_width
        left = max(0, math.ceil(self.pick_seconds - self.clock))
        if w < 128:
            self._box(d, 16, w - 4)
            word = self._word(str(left) if self.phase == "pick" else "GO!", (255, 230, 60))
            paste(img, word, (16 + w - 4 - word.width) // 2, 12)
            return
        self._box(d, 24, w - 24)
        noun = "DUCK" if self.animal == "ducks" else "HORSE"
        if self.phase == "go":
            lines = [self._word("AND THEY'RE OFF!", (255, 230, 60))]
        else:
            lines = [self._word(f"PICK YOUR {noun}!", (255, 255, 255)),
                     self._word(f"STARTS IN {left}", (255, 220, 60))]
        ys = [12] if len(lines) == 1 else [8, 17]
        for word, y in zip(lines, ys):
            paste(img, word, (w - word.width) // 2, y)

    def _winner(self, img, d) -> None:
        w = self.panel_width
        win = self.finish_order[0]
        name, color = LANES[win]
        line = f"{win + 1} {name} WINS!"
        if w < FONT_TEXT.text_width(line) + 12:
            line = f"{win + 1} WINS!"
        tw = FONT_TEXT.text_width(line)
        self._box(d, max(2, (w - tw) // 2 - 8), min(w - 3, (w + tw) // 2 + 8))
        glow = mix(color, (255, 255, 255), 0.25 + 0.25 * math.sin(self.t * 8))
        text(d, line, (w - tw) // 2, 6 - FONT_TEXT.cap_top, glow, FONT_TEXT)
        if w >= 160 and self.n >= 3:
            # 2ND: 5   3RD: 1, each number in its lane's color
            x = (w - (FONT_5X7.text_width("2ND: 0") + FONT_5X7.text_width("3RD: 0") + 12)) // 2
            for place, i in zip(("2ND: ", "3RD: "), self.finish_order[1:3]):
                paste(img, self._word(place, (200, 200, 200)), x, 19)
                x += FONT_5X7.text_width(place) + 1
                paste(img, self._word(str(i + 1), LANES[i][1]), x, 19)
                x += FONT_5X7.text_width(str(i + 1)) + 10
