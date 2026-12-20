"""Pixel art: one screen that plays animations from a list you pick on the web page.

Each time it comes around, a themed strip scrolls in first (bubbles before the aquarium,
embers before the fire...), the ticker stops while the animation plays (seconds each, a
few in a row if you like), and the same kind of strip follows it out. The same screen
also makes the short break between other screens (between_screens) and fills the
fun-only times.
"""

from __future__ import annotations

import random

from ...canvas import Frame
from ..base import AnimatedScreen

ANIMATION_KEYS = ["aquarium", "fire", "life", "code", "lava", "city", "mountains", "beach", "desert",
                  "winter", "aurora", "synthwave", "runner", "space", "aliens", "bounce", "gifs"]
TITLES = {"aquarium": "Aquarium", "fire": "Fireplace", "life": "Game of Life", "code": "Falling code",
          "lava": "Lava lamp", "city": "City skyline", "mountains": "Mountains", "beach": "Beach sunset",
          "desert": "Desert night", "winter": "Snowy village", "aurora": "Northern lights",
          "synthwave": "Synthwave", "runner": "Robot runner", "space": "Space battle",
          "aliens": "Alien march", "bounce": "Corner bounce", "gifs": "Your GIFs"}
# Animations that are new since your config.toml was made default to on.
DEFAULT_OFF = {"gifs"}
LEAD = 96            # pixels of themed intro and outro around each animation
# Drawn wider than the panel and faded in and out at their edges (the others get a strip of
# themed sparkles: embers for the fire, coins for the runner...).
WIDE = {"aquarium", "city", "mountains", "beach", "desert", "winter", "aurora", "synthwave", "life", "code",
        "lava", "space"}


def animation_classes() -> dict:
    from .arcade import AlienMarch, CornerBounce, Runner, SpaceBattle
    from .generative import CodeRain, Fireplace, LavaLamp, Life
    from .gifs import GifPlayer
    from .scapes import Aurora, Beach, Desert, Mountains, Synthwave, Winter
    from .scenes import Aquarium, CitySkyline

    return {"aquarium": Aquarium, "fire": Fireplace, "life": Life, "code": CodeRain, "lava": LavaLamp,
            "city": CitySkyline, "mountains": Mountains, "beach": Beach, "desert": Desert,
            "winter": Winter, "aurora": Aurora, "synthwave": Synthwave, "runner": Runner, "space": SpaceBattle,
            "aliens": AlienMarch, "bounce": CornerBounce, "gifs": GifPlayer}


class PixelArtScreen(AnimatedScreen):
    fun = True
    fps = 30.0
    lead_in = lead_out = LEAD

    def __init__(self, chosen: list[str], seconds: float = 20.0, per_turn: int = 1, shuffle: bool = True,
                 options: dict | None = None, gif_names: list[str] | None = None, tile_gifs: bool = True,
                 seconds_each: dict[str, float] | None = None):
        super().__init__()
        from PIL import Image  # noqa: F401  (needs Pillow: say so when the screen is built)

        self.classes = animation_classes()
        self.chosen = [c for c in chosen if c in self.classes] or ["aquarium"]
        self.seconds = max(3.0, float(seconds))
        self.seconds_each = {k: float(v) for k, v in (seconds_each or {}).items() if v}   # 0 = the default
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
        self.length = self.seconds
        self.hold_clock = self.turn_start = 0.0
        self.holding = False
        self.wide = False
        self.shown = 0
        self.last_key = ""
        if "gifs" in self.chosen:
            self.refresh_interval = 6 * 3600.0     # load (and download) the GIFs in the background

    @classmethod
    def from_config(cls, cfg: dict, between: bool = False, fun_times_only: bool = False) -> "PixelArtScreen":
        from .gifs import all_gif_names

        p = cfg.get("pixelart", {})
        chosen = [k for k in ANIMATION_KEYS if p.get(k, k not in DEFAULT_OFF)]
        screen = cls(chosen, p.get("between_seconds", 8) if between else p.get("seconds", 20),
                     1 if between else p.get("per_turn", 1), p.get("order", "shuffle") == "shuffle",
                     {"train_text": p.get("train_text", ""), "city_style": p.get("city_style", "any")},
                     all_gif_names(p.get("gif_links") or []),
                     p.get("tile_gifs", True),
                     None if between else {k: p.get(f"{k}_seconds", 0) for k in ANIMATION_KEYS})
        screen.between = between
        screen.only_fun_times = fun_times_only
        if between:
            screen.lead_in = screen.lead_out = LEAD // 2
            screen.between_every = max(1, int(p.get("between_every", 1)))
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
        self.length = max(3.0, self.seconds_each.get(key, self.seconds))
        # Scenes are drawn wider than the panel and fade in and out at their own edges
        # (the city's sky and buildings appear out of the dark); the rest get a themed strip.
        self.wide = key in WIDE and bool(self.lead_in or self.lead_out)
        width = self.width if self.wide else self.panel_width
        core = (self.lead_in, self.lead_in + self.panel_width) if self.wide else (0, width)
        options = {**self.options, "seconds": self.length, "_gifs": self.gifs, "core": core}
        try:
            self.anim = self.classes[key](width, 32, self.rng, options)
        except Exception as exc:                  # one broken animation never stops the rest
            self.last_error = exc
            key, self.wide = "aquarium", False
            self.anim = self.classes[key](self.panel_width, 32, self.rng, {**options, "core": (0, self.panel_width)})
        from .transitions import KINDS, Transition

        strips = not self.wide
        self.intro = Transition(KINDS.get(key, "sparkle"), self.lead_in, self.rng) if strips and self.lead_in else None
        self.outro = Transition(KINDS.get(key, "sparkle"), self.lead_out, self.rng) if strips and self.lead_out else None

    def start(self) -> None:
        self.shown = 0
        self.hold_clock = self.turn_start = 0.0
        self._begin()

    def arrived(self) -> None:
        super().arrived()
        self.hold_clock = self.turn_start = 0.0
        self.holding = True                       # its seconds count from now, not while scrolling in

    def hold_ended(self) -> None:
        super().hold_ended()
        self.holding = False

    def render(self, dt: float) -> Frame:
        if self.holding:
            self.hold_clock += dt
            if self.hold_clock - self.turn_start >= self.length and self.shown + 1 < self.per_turn:
                self.shown += 1                   # the next one, while the ticker's still stopped
                self.turn_start = self.hold_clock
                self._begin()
        try:
            self.anim.step(dt)
            pic = self.anim.image()
        except Exception as exc:
            self.last_error = exc
            self._begin()
            pic = self.anim.image()
        if not (self.lead_in or self.lead_out):
            return Frame(self.panel_width, 32, pic.tobytes())
        from PIL import Image, ImageDraw

        if self.wide:
            img = pic.copy()
            img.paste((0, 0, 0), (0, 0), self._fade_mask())                # in and out of the dark
            return Frame(self.width, 32, img.tobytes())
        img = Image.new("RGB", (self.width, 32))
        img.paste(pic, (self.lead_in, 0))
        img.paste((0, 0, 0), (self.lead_in, 0), self._edges())             # soft edges into the strips
        d = ImageDraw.Draw(img)
        self.clock = getattr(self, "clock", 0.0) + dt
        if self.intro:
            self.intro.draw(d, 0, self.clock, True)
        if self.outro:
            self.outro.draw(d, self.lead_in + self.panel_width, self.clock, False)
        return Frame(self.width, 32, img.tobytes())

    def _fade_mask(self):
        """How dark each column of a wide scene is: black at the far ends, easing to none
        where the panel-wide part begins."""
        key = (self.width, self.lead_in, self.lead_out)
        if getattr(self, "_fade_key", None) != key:
            from PIL import Image, ImageDraw

            mask = Image.new("L", (self.width, 32), 0)
            d = ImageDraw.Draw(mask)
            for lead, xs in ((self.lead_in, range(self.lead_in)),
                             (self.lead_out, range(self.width - 1, self.width - 1 - self.lead_out, -1))):
                for n, x in enumerate(xs):
                    k = (n + 0.5) / lead                       # 0 at the far end, 1 at the panel part
                    ease = k * k * (3 - 2 * k)
                    d.line([(x, 0), (x, 31)], fill=round(255 * (1 - ease) ** 1.3))
            self._fade, self._fade_key = mask, key
        return self._fade

    def _edges(self):
        """A mask that darkens the animation's first and last few columns."""
        if getattr(self, "_edge_mask", None) is None or self._edge_mask.width != self.panel_width:
            from PIL import Image, ImageDraw

            mask = Image.new("L", (self.panel_width, 32), 0)
            d = ImageDraw.Draw(mask)
            for k in range(14):
                v = round(255 * (1 - (k + 1) / 15) ** 1.5)
                d.line([(k, 0), (k, 31)], fill=v)
                d.line([(self.panel_width - 1 - k, 0), (self.panel_width - 1 - k, 31)], fill=v)
            self._edge_mask = mask
        return self._edge_mask

    def keep_holding(self, elapsed: float) -> bool:
        return self.shown + 1 < self.per_turn or self.hold_clock - self.turn_start < self.length
