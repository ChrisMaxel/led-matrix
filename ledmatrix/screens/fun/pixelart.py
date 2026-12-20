"""Pixel art: one screen that plays animations from a list you pick on the web page.

Each time it comes around, the ticker stops on it while it plays (seconds each, a few
in a row if you like), then scrolls on. The same screen also makes the short break
between other screens (between_screens) and fills the fun-only times.
"""

from __future__ import annotations

import random

from ...canvas import Frame
from ..base import AnimatedScreen

ANIMATION_KEYS = ["aquarium", "fire", "life", "code", "lava", "city", "train", "runner", "space",
                  "aliens", "bounce", "gifs"]


def animation_classes() -> dict:
    from .arcade import AlienMarch, CornerBounce, Runner, SpaceBattle
    from .generative import CodeRain, Fireplace, LavaLamp, Life
    from .gifs import GifPlayer
    from .scenes import Aquarium, CitySkyline, Train

    return {"aquarium": Aquarium, "fire": Fireplace, "life": Life, "code": CodeRain, "lava": LavaLamp,
            "city": CitySkyline, "train": Train, "runner": Runner, "space": SpaceBattle,
            "aliens": AlienMarch, "bounce": CornerBounce, "gifs": GifPlayer}


class PixelArtScreen(AnimatedScreen):
    fun = True
    fps = 30.0

    def __init__(self, chosen: list[str], seconds: float = 20.0, per_turn: int = 1, shuffle: bool = True,
                 options: dict | None = None, gif_names: list[str] | None = None, tile_gifs: bool = True):
        super().__init__()
        from PIL import Image  # noqa: F401  (needs Pillow: say so when the screen is built)

        self.classes = animation_classes()
        self.chosen = [c for c in chosen if c in self.classes] or ["aquarium"]
        self.seconds = max(3.0, float(seconds))
        self.per_turn = max(1, int(per_turn))
        self.shuffle = shuffle
        self.options = dict(options or {})
        self.gif_names = gif_names or []
        self.tile_gifs = tile_gifs
        self.gifs: list[tuple[list[bytes], list[float]]] = []
        self.gif_errors: list[str] = []
        self.rng = random.Random()
        self.queue: list[str] = []
        self.anim = None
        self.elapsed = 0.0
        self.shown = 0
        self.last_key = ""
        if "gifs" in self.chosen:
            self.refresh_interval = 6 * 3600.0     # load (and download) the GIFs in the background

    @classmethod
    def from_config(cls, cfg: dict, between: bool = False, fun_times_only: bool = False) -> "PixelArtScreen":
        from .gifs import all_gif_names

        p = cfg.get("pixelart", {})
        chosen = [k for k in ANIMATION_KEYS if p.get(k, k != "gifs")]
        screen = cls(chosen, p.get("between_seconds", 8) if between else p.get("seconds", 20),
                     1 if between else p.get("per_turn", 1), p.get("order", "shuffle") == "shuffle",
                     {"train_text": p.get("train_text", "")}, all_gif_names(p.get("gif_links") or []),
                     p.get("tile_gifs", True))
        screen.between = between
        screen.only_fun_times = fun_times_only
        if between:
            screen.chosen = [c for c in screen.chosen if c not in ("train",)] or screen.chosen
        return screen

    # -- data (GIFs) -----------------------------------------------------------------

    def update_data(self) -> None:
        from .gifs import gif_bytes, load

        gifs, errors = [], []
        for name in self.gif_names:
            try:
                gifs.append(load(gif_bytes(name), self.panel_width, 32, self.tile_gifs))
            except Exception as exc:
                errors.append(f"{name}: {exc}")
        self.gifs, self.gif_errors = gifs, errors
        if errors and not gifs:
            raise ValueError(errors[0])

    # -- showing -----------------------------------------------------------------------

    def _next_key(self) -> str:
        keys = [k for k in self.chosen if k != "gifs" or self.gifs] or ["aquarium"]
        if not self.shuffle:
            i = (keys.index(self.last_key) + 1) % len(keys) if self.last_key in keys else 0
            return keys[i]
        if not self.queue:
            self.queue = self.rng.sample(keys, len(keys))
            if len(self.queue) > 1 and self.queue[0] == self.last_key:
                self.queue.append(self.queue.pop(0))
        return self.queue.pop(0)

    def _begin(self) -> None:
        key = self._next_key()
        self.last_key = key
        options = {**self.options, "seconds": self.seconds, "_gifs": self.gifs}
        try:
            self.anim = self.classes[key](self.panel_width, 32, self.rng, options)
        except Exception as exc:                  # one broken animation never stops the rest
            self.last_error = exc
            self.anim = self.classes["aquarium"](self.panel_width, 32, self.rng, options)
        self.elapsed = 0.0

    def start(self) -> None:
        self.shown = 0
        self._begin()

    def render(self, dt: float) -> Frame:
        self.elapsed += dt
        if self.elapsed >= self.seconds and self.shown + 1 < self.per_turn:
            self.shown += 1
            self._begin()
        try:
            self.anim.step(dt)
            img = self.anim.image()
        except Exception as exc:
            self.last_error = exc
            self._begin()
            img = self.anim.image()
        return Frame(self.panel_width, 32, img.tobytes())

    def keep_holding(self, elapsed: float) -> bool:
        return elapsed < self.seconds * self.per_turn
