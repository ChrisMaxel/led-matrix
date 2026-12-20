"""Base class for content shown on the panel (scores, weather, stocks, ...)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from ..canvas import Canvas

if TYPE_CHECKING:
    from ..alerts import Alert
    from ..schedule import Schedule


class Screen:
    """One segment of the scrolling ticker.

    A screen draws its content onto a canvas starting at x=0 and returns how
    wide that content is. The content can be wider than the panel; the ticker
    scrolls every screen past, side by side.

    Slow work such as fetching data from an API belongs in update_data(),
    which the app calls in a background thread. Never fetch inside draw().
    """

    #: If > 0, the app calls update_data() in a background thread this often (seconds).
    refresh_interval: float = 0.0

    #: Scroll speed (pixels/second) while this screen is in the middle of the panel.
    #: None = the app's default speed. Set per screen in config.toml under [speeds].
    speed: float | None = None

    #: Set by the app when the last update_data() call failed (None = OK).
    last_error: Exception | None = None

    #: When this screen shows (days and times). None = always. From config.toml [[screens]].
    schedule: "Schedule | None" = None

    #: True = while it has something to show, it appears between every other screen
    #: (e.g. a live score, a weather warning) instead of taking its turn once.
    interleave: bool = False

    #: Set this (from update_data) to flash a full-panel alert once, e.g. "TOUCHDOWN!".
    pending_alert: "Alert | None" = None

    #: The name this screen was added with in config.toml (for the status page).
    entry: str = ""

    #: When update_data() last succeeded (for the status page).
    last_update: datetime | None = None

    #: time.monotonic() when update_data() last finished, worked or not (start-up screen).
    last_try: float | None = None

    #: Counts update_data() calls; the ticker redraws a screen when this changes.
    data_version: int = 0

    #: Seconds between redraws while it's on the panel (None = the ticker's default,
    #: a few seconds). A countdown that ticks every second sets 1.
    redraw_every: float | None = None

    #: A light-hearted screen (pixel art, the pet, the race): during the fun-only times
    #: set on the Pixel art screen, only these show.
    fun: bool = False

    #: True = shown after every other screen (the short pixel-art break between screens).
    between: bool = False

    #: True = only shown during the fun-only times (pixel art when no fun screen is on).
    only_fun_times: bool = False

    #: The panel's width in pixels (set by the ticker before anything is drawn).
    panel_width: int = 128

    #: Animated screens (see AnimatedScreen) draw a new picture every frame.
    animated: bool = False

    def content_version(self):
        """Changes whenever the screen's picture may have changed (new data). Screens
        that show another screen's data return that screen's version."""
        return self.data_version

    def active(self, now: datetime | None = None) -> bool:
        """Whether the screen's schedule says it should show right now."""
        return self.schedule is None or self.schedule.active(now)

    def update_data(self) -> None:
        """Hook for fetching fresh data (weather, scores, quotes...)."""

    def draw(self, canvas: Canvas) -> int:
        """Draw content with its left edge at x=0. Return its width in pixels."""
        raise NotImplementedError

    def draw_status(self, canvas: Canvas, what: str) -> int:
        """'LOADING WEATHER...' or, after a failed update, 'WEATHER UNAVAILABLE'."""
        from ..fonts import CENTER_Y

        if self.last_error:
            return canvas.draw_text(f"{what} UNAVAILABLE", 0, CENTER_Y, (255, 80, 80))
        return canvas.draw_text(f"LOADING {what}...", 0, CENTER_Y, (235, 235, 235))


class AnimatedScreen(Screen):
    """A screen that moves: pixel art, a race, the pet, a radar loop, the live scoreboard.

    It's exactly as wide as the panel. When it scrolls fully onto the panel the ticker
    stops there while keep_holding() says so (`hold` seconds by default), and asks for
    a new picture every frame (render(), at up to `fps` pictures a second) the whole
    time it's on the panel, scrolling in and out included.

    render() runs in the main loop, so it has to be quick: draw with Pillow (C speed)
    or copy prepared pictures, never pixel by pixel across the whole panel in Python.
    Data still comes from update_data(), in the background.
    """

    animated = True
    hold: float = 15.0        # seconds it stays on the panel each time it comes around
    fps: float = 30.0         # pictures per second (the panel itself may run faster)
    GAP = 1.0                 # off the panel this long = the next showing starts fresh

    def __init__(self) -> None:
        self._picture = None
        self._last_call: float | None = None
        self._started_at = -1e9
        self._since_render = 0.0

    def draw(self, canvas: Canvas) -> int:
        """Its place on the strip: the ticker shows the live picture there instead."""
        return self.panel_width

    def frame(self, dt: float):
        """This frame's picture (a Frame as wide as the panel)."""
        import time

        now = time.monotonic()
        if self._last_call is None or now - self._last_call > self.GAP:
            self._restart(now)
        self._last_call = now
        self._since_render += dt
        if self._picture is None or self._since_render >= 1.0 / self.fps:
            step, self._since_render = self._since_render, 0.0
            self._picture = self.render(step)
        return self._picture

    def _restart(self, now: float) -> None:
        self.start()
        self._started_at = now
        self._picture, self._since_render = None, 0.0

    def arrived(self) -> None:
        """The ticker just stopped on it. If it's been on the panel all along (between two
        short screens), begin a new show anyway."""
        import time

        now = time.monotonic()
        if now - self._started_at > 2.0:
            self._restart(now)

    def start(self) -> None:
        """It's coming onto the panel (again): begin a new show."""

    def render(self, dt: float):
        """Advance by dt seconds and return the picture: a Frame (panel_width x 32)."""
        raise NotImplementedError

    def keep_holding(self, elapsed: float) -> bool:
        """Whether the scroll should stay stopped on it, `elapsed` seconds in."""
        return elapsed < self.hold
