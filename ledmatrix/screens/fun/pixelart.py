"""Pixel art: animations and scenes, each a screen of its own (art/farm, art/city...),
plus the Pixel art mix (fun/pixelart), which plays the ones you tick, taking turns.

Each time one comes around, it scrolls in out of the dark (or behind a themed strip:
bubbles before the aquarium, embers before the fire...), the ticker stops while it plays,
and it scrolls out the same way. The mix also makes the short break between other
screens (between_screens) and fills the fun-only times.

The scenes in WEATHER follow the real weather at home (sky.py), or the look and time of
day picked for them.
"""

from __future__ import annotations

import random
import threading
import time

from ...canvas import Frame
from ..base import AnimatedScreen

ANIMATION_KEYS = ["aquarium", "fire", "life", "code", "lava", "city", "mountains", "beach", "desert",
                  "winter", "aurora", "synthwave", "farm", "lake", "garden", "campfire", "roadtrip", "window",
                  "stadium", "lighthouse", "fireworks", "deepsea", "runner", "space", "aliens", "bounce", "gifs"]
TITLES = {"aquarium": "Aquarium", "fire": "Fireplace", "life": "Game of Life", "code": "Falling code",
          "lava": "Lava lamp", "city": "City skyline", "mountains": "Mountains", "beach": "Beach sunset",
          "desert": "Desert night", "winter": "Snowy village", "aurora": "Northern lights",
          "synthwave": "Synthwave", "farm": "Farm", "lake": "Lake cabin", "garden": "Garden",
          "campfire": "Campfire", "roadtrip": "Road trip", "window": "Cozy window", "stadium": "Football stadium",
          "lighthouse": "Lighthouse", "fireworks": "Fireworks", "deepsea": "Deep sea",
          "runner": "Robot runner", "space": "Space battle",
          "aliens": "Alien march", "bounce": "Corner bounce", "gifs": "Your GIFs"}
# Animations that are new since your config.toml was made default to on.
DEFAULT_OFF = {"gifs"}
LEAD = 96            # pixels of themed intro and outro around each animation
# Drawn wider than the panel and faded in and out at their edges (the others get a strip of
# themed sparkles: embers for the fire, coins for the runner...).
WIDE = {"aquarium", "city", "mountains", "beach", "desert", "winter", "aurora", "synthwave", "life", "code",
        "lava", "space", "farm", "lake", "garden", "campfire", "roadtrip", "window", "stadium", "lighthouse",
        "fireworks", "deepsea"}
# Scenes under the real sky: rain, snow, fog, storms, the season, day and night.
WEATHER = {"farm", "lake", "garden", "campfire", "roadtrip", "window", "stadium", "lighthouse"}
WEATHER_EVERY = 15 * 60.0      # seconds between weather checks


def animation_classes() -> dict:
    from .arcade import AlienMarch, CornerBounce, Runner, SpaceBattle
    from .generative import CodeRain, Fireplace, LavaLamp, Life
    from .gifs import GifPlayer
    from .outdoors import Campfire, Farm, Garden, Lake, RoadTrip
    from .places import CozyWindow, DeepSea, Fireworks, Lighthouse, Stadium
    from .scapes import Aurora, Beach, Desert, Mountains, Synthwave, Winter
    from .scenes import Aquarium, CitySkyline

    return {"aquarium": Aquarium, "fire": Fireplace, "life": Life, "code": CodeRain, "lava": LavaLamp,
            "city": CitySkyline, "mountains": Mountains, "beach": Beach, "desert": Desert,
            "winter": Winter, "aurora": Aurora, "synthwave": Synthwave, "farm": Farm, "lake": Lake,
            "garden": Garden, "campfire": Campfire, "roadtrip": RoadTrip, "window": CozyWindow,
            "stadium": Stadium, "lighthouse": Lighthouse, "fireworks": Fireworks, "deepsea": DeepSea,
            "runner": Runner, "space": SpaceBattle, "aliens": AlienMarch, "bounce": CornerBounce, "gifs": GifPlayer}


class PixelArtScreen(AnimatedScreen):
    fun = True
    fps = 30.0
    lead_in = lead_out = LEAD
    breaks = False          # True = Pixel art between screens (fun/breaks)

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
        self.looks: dict[str, str] = {}           # each scene's weather look and time of day ("live" = real)
        self.times: dict[str, str] = {}
        self.home: tuple[float | None, float | None] = (None, None)    # the first weather city
        self.sky_error: Exception | None = None
        self._gifs_at = -1e9
        self._pending: dict | None = None         # the next show, made ahead of time (see _prepare)
        self._prep_lock = threading.Lock()
        self._set_refresh()

    def _set_refresh(self) -> None:
        """Check the weather (and load the GIFs) in the background when it shows any of them."""
        if any(k in WEATHER for k in self.chosen) and self.home[0] is not None:
            self.refresh_interval = WEATHER_EVERY
        elif "gifs" in self.chosen:
            self.refresh_interval = 6 * 3600.0     # load (and download) the GIFs in the background
        else:
            self.refresh_interval = 0.0

    @classmethod
    def from_config(cls, cfg: dict, between: bool = False, fun_times_only: bool = False,
                    only: str = "") -> "PixelArtScreen":
        """The Pixel art mix from config.toml's [pixelart], or with only="farm" that one scene
        on its own (its own screen, art/farm)."""
        from .gifs import all_gif_names

        p = cfg.get("pixelart", {})
        chosen = [only] if only else [k for k in ANIMATION_KEYS if p.get(k, k not in DEFAULT_OFF)]
        city = (cfg.get("weather", {}).get("cities") or [{}])[0]
        screen = cls(chosen, p.get("between_seconds", 8) if between else p.get("seconds", 20),
                     1 if between or only else p.get("per_turn", 1), p.get("order", "shuffle") == "shuffle",
                     {"train_text": p.get("train_text", ""), "city_style": p.get("city_style", "any"),
                      "stadium_colors": p.get("stadium_colors", "green-gold"), "city_name": city.get("name", "")},
                     all_gif_names(p.get("gif_links") or []),
                     p.get("tile_gifs", True),
                     None if between else {k: p.get(f"{k}_seconds", 0) for k in ANIMATION_KEYS})
        screen.looks = {k: str(p.get(f"{k}_look", "live")) for k in WEATHER}
        screen.times = {k: str(p.get(f"{k}_time", "live")) for k in WEATHER}
        screen.home = (city.get("latitude"), city.get("longitude"))
        screen._set_refresh()
        screen.between = between
        screen.only_fun_times = fun_times_only
        if between:
            screen.lead_in = screen.lead_out = LEAD // 2
            screen.between_every = max(1, int(p.get("between_every", 1)))
        if only:
            screen.name = only
        return screen

    @classmethod
    def breaks_from_config(cls, cfg: dict) -> "PixelArtScreen":
        """Pixel art between screens (fun/breaks): a short scene between the other screens,
        a different one each time, from its own list under [breaks]."""
        b = cfg.get("breaks", {})
        screen = cls.from_config(cfg, between=True)
        screen.chosen = [k for k in ANIMATION_KEYS if b.get(k, k not in DEFAULT_OFF)] or ["aquarium"]
        screen.seconds = max(3.0, float(b.get("seconds", 8)))
        screen.length = screen.seconds
        screen.between_every = max(1, int(b.get("every", 1)))
        screen.breaks = True
        screen._set_refresh()
        return screen

    # -- data (the weather, GIFs) ------------------------------------------------------

    def update_data(self) -> None:
        if any(k in WEATHER for k in self.chosen):
            from . import sky

            try:
                sky.refresh(*self.home)
                self.sky_error = None
            except Exception as exc:              # no internet: the scenes go by the clock and calendar
                self.sky_error = exc
        if not self.gif_names or "gifs" not in self.chosen or time.monotonic() - self._gifs_at < 6 * 3600:
            return
        from .gifs import gif_bytes, load

        gifs, errors = [], []
        for name in self.gif_names:
            try:
                gifs.append(load(gif_bytes(name), self.panel_width, 32, self.tile_gifs))
            except Exception as exc:
                errors.append(f"{name}: {exc}")
        self.gifs, self.gif_errors = gifs, errors
        self._gifs_at = time.monotonic()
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

    def _shape(self) -> tuple[int, int, int]:
        return self.lead_in, self.panel_width, self.lead_out

    def _plan(self) -> dict:
        """The next show: which animation, made and ready to go (a scene takes a moment to
        build, so this is done ahead of time where it can be, see _prepare)."""
        key = self._next_key()
        length = max(3.0, self.seconds_each.get(key, self.seconds))
        # Scenes are drawn wider than the panel and fade in and out at their own edges
        # (the city's sky and buildings appear out of the dark); the rest get a themed strip.
        wide = key in WIDE and bool(self.lead_in or self.lead_out)
        width = self.width if wide else self.panel_width
        core = (self.lead_in, self.lead_in + self.panel_width) if wide else (0, width)
        options = {**self.options, "seconds": length, "_gifs": self.gifs, "core": core}
        if key in WEATHER:
            from . import sky

            options["sky"] = sky.current(*self.home, self.looks.get(key, "live"), self.times.get(key, "live"))
        try:
            anim = self.classes[key](width, 32, self.rng, options)
        except Exception as exc:                  # one broken animation never stops the rest
            self.last_error = exc
            key, wide = "aquarium", False
            anim = self.classes[key](self.panel_width, 32, self.rng, {**options, "core": (0, self.panel_width)})
        from .transitions import KINDS, Transition

        strips = not wide
        kind = KINDS.get(key, "sparkle")
        return {"key": key, "length": length, "wide": wide, "anim": anim,
                "intro": Transition(kind, self.lead_in, self.rng) if strips and self.lead_in else None,
                "outro": Transition(kind, self.lead_out, self.rng) if strips and self.lead_out else None,
                "shape": self._shape(), "made": time.monotonic()}

    def _begin(self, plan: dict | None = None) -> None:
        plan = plan or self._plan()
        self.last_key, self.length, self.wide = plan["key"], plan["length"], plan["wide"]
        self.anim, self.intro, self.outro = plan["anim"], plan["intro"], plan["outro"]
        self.anim_shape = plan["shape"]

    def _prepare(self) -> None:
        """Make the next show now, in the background, so the main loop doesn't have to when
        it scrolls on (building a scene takes about a tenth of a second on a Pi 3)."""
        with self._prep_lock:
            p = self._pending
            if p is None or p["shape"] != self._shape() or time.monotonic() - p["made"] > 600:
                self._pending = self._plan()

    def _prepare_soon(self) -> None:
        threading.Thread(target=self._quietly_prepare, daemon=True).start()

    def _quietly_prepare(self) -> None:
        try:
            self._prepare()
        except Exception as exc:                  # start() makes it the usual way instead
            self.last_error = exc

    def draw(self, canvas) -> int:
        """Its place on the strip (the ticker lays this out in the background): a good time
        to get the next show ready."""
        self._quietly_prepare()
        return super().draw(canvas)

    def start(self) -> None:
        self.shown = 0
        self.hold_clock = self.turn_start = 0.0
        with self._prep_lock:
            plan, self._pending = self._pending, None
        if plan is not None and (plan["shape"] != self._shape() or time.monotonic() - plan["made"] > 600):
            plan = None                           # made for another panel, or long ago (the sky's moved on)
        self._begin(plan)

    def arrived(self) -> None:
        super().arrived()
        self.hold_clock = self.turn_start = 0.0
        self.holding = True                       # its seconds count from now, not while scrolling in

    def hold_ended(self) -> None:
        super().hold_ended()
        self.holding = False
        self._prepare_soon()                      # the next show, ready by the time it comes around

    def render(self, dt: float) -> Frame:
        if self.anim is None or getattr(self, "anim_shape", None) != self._shape():
            self._begin()                         # the panel changed size under it: make it again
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
