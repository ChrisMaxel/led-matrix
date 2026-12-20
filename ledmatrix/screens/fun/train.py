"""The train: a little steam train that rolls through between screens, wheels turning
and smoke puffing, pulling holiday cars in December, cargo the rest of the year, and
your own banner car. It moves with the scroll; it never stops it."""

from __future__ import annotations

import random
from datetime import datetime

from PIL import Image, ImageDraw

from ...canvas import Frame
from ..base import AnimatedScreen
from .scenes import Train
from .sprites import Particles, is_night, scale

PAD = 24                      # empty track before and after the train


class TrainScreen(AnimatedScreen):
    fun = True
    between = True
    holds = False
    fps = 24.0

    def __init__(self, banner: str = "", every: int = 5):
        super().__init__()
        self.banner = banner
        self.between_every = max(1, int(every))
        self.rng = random.Random()
        self.train = Train(64, 32, self.rng, {"train_text": banner, "seconds": 20})
        self.length = self.train.length

    @property
    def width(self) -> int:
        return self.length + 2 * PAD

    def start(self) -> None:
        self.train = Train(64, 32, self.rng, {"train_text": self.banner, "seconds": 20})
        self.length = self.train.length          # the same every time: the cars are all one size
        self.train.night = is_night(datetime.now().hour + datetime.now().minute / 60)
        self.smoke = Particles()
        self.puff = 0.0
        self.t = 0.0

    def render(self, dt: float) -> Frame:
        self.t += dt
        tr = self.train
        tr.t = self.t
        w = self.width
        self.puff -= dt
        if self.puff <= 0:                       # smoke drifts back over the cars as it "moves"
            self.puff = 0.14
            self.smoke.add(PAD + 6, 32 - 21, self.rng.uniform(10, 22) + self.scroll_speed * 0.5,
                           self.rng.uniform(-9, -5), self.rng.uniform(1.0, 1.7),
                           (80, 80, 95) if tr.night else (130, 130, 140))
        self.smoke.step(dt)
        img = Image.new("RGB", (w, 32))
        d = ImageDraw.Draw(img)
        k = 0.45 if tr.night else 0.8
        for x in range(0, w, 4):                                # ties and rails
            d.line([(x, 30), (x + 2, 30)], fill=scale((110, 70, 40), k))
        d.line([(0, 29), (w - 1, 29)], fill=scale((150, 150, 160), k))
        for x, y, _, _, life, max_life, color, _ in self.smoke.items:
            rad = 1 + (1 - life / max_life) * 1.5
            d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=scale(color, 0.4 + 0.6 * life / max_life))
        x = float(PAD)
        base = 32 - 4
        angle = -self.t * self.scroll_speed / 2.0
        for kind, cw in tr.cars:
            tr._car(img, d, kind, x, cw, base, angle)
            x += cw + 2
            d.line([(round(x - 2), base - 4), (round(x - 1), base - 4)], fill=(80, 80, 80))
        return Frame(w, 32, img.tobytes())
