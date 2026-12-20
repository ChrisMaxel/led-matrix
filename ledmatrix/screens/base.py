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

    #: A "between" screen comes after every this many other screens.
    between_every: int = 1

    #: Where the ticker last put it on the panel, and how fast it's scrolling (animated screens).
    at_x: int = 0
    scroll_speed: float = 25.0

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
    """A screen that moves: pixel art, a race, the dog, a radar loop, the live scoreboard.

    Its main part is exactly as wide as the panel (plus an optional lead-in and lead-out
    strip). When the main part reaches the left edge the ticker stops there while
    keep_holding() says so (`hold` seconds by default; holds = False never stops).

    Its pictures are made in the background (App's animation thread calls advance(),
    at up to `fps` a second, while it's on the panel); the main loop only copies the
    latest one (picture()), so a slow picture never makes the scroll stutter. Draw with
    Pillow (C speed) or copy prepared pictures, never pixel by pixel in Python. Data
    still comes from update_data(), in its own background thread.
    """

    animated = True
    holds: bool = True        # False = it moves along with the scroll and never stops it
    hold: float = 15.0        # seconds it stays on the panel each time it comes around
    lead_in: int = 0          # pixels of intro before the main part, and of outro after it
    lead_out: int = 0         # (bubbles before an aquarium): the stop is on the main part
    fps: float = 30.0         # pictures per second (the panel itself may run faster)
    GAP = 1.0                 # off the panel this long = the next showing starts fresh
    SEEN = 0.4                # seconds after the main loop last asked: still on the panel

    def __init__(self) -> None:
        import threading

        self._picture = None
        self._seen = -1e9               # when the main loop last asked for a picture
        self._last_render: float | None = None
        self._restart_flag = True
        self._started_at = -1e9
        self._show_done = False         # this show already had its stop: the next stop starts a new one
        self._lock = threading.Lock()   # start() and render() never run at the same time
        self._last_call: float | None = None    # frame() (tests and tools)
        self._since_render = 0.0

    @property
    def width(self) -> int:
        """How wide its picture is: the lead-in, the panel-wide main part, the lead-out."""
        return self.lead_in + self.panel_width + self.lead_out

    def draw(self, canvas: Canvas) -> int:
        """Its place on the strip: the ticker shows the live picture there instead."""
        return self.width

    # -- made in the background, shown by the main loop ----------------------------------

    def picture(self):
        """The main loop's picture for this frame: the latest one made in the background.
        Coming back onto the panel starts a new show (that first picture is made now)."""
        import time

        now = time.monotonic()
        if now - self._seen > self.GAP:
            self._restart_flag = True
        self._seen = now
        if self._picture is None or self._restart_flag:
            self.advance(now, force=True)
        return self._picture

    def on_panel(self, now: float) -> bool:
        return now - self._seen < self.SEEN

    def advance(self, now: float, force: bool = False) -> bool:
        """Make the next picture if it's time. True if one was made."""
        if not force and self._last_render is not None and now - self._last_render < 1.0 / self.fps:
            return False
        if not self._lock.acquire(blocking=force):
            return False
        try:
            if self._restart_flag:
                self._restart_flag = False
                self._show_done = False
                self.start()
                self._started_at, self._last_render = now, None
            dt = 1.0 / self.fps if self._last_render is None else min(0.1, now - self._last_render)
            self._last_render = now
            self._picture = self.render(dt)
        finally:
            self._lock.release()
        return True

    def frame(self, dt: float):
        """Make and return a picture right now, dt seconds after the last (tests, tools)."""
        import time

        now = time.monotonic()
        with self._lock:
            if self._last_call is None or now - self._last_call > self.GAP:
                self.start()
                self._started_at = now
                self._picture, self._since_render = None, 0.0
            self._last_call = now
            self._since_render += dt
            if self._picture is None or self._since_render >= 1.0 / self.fps:
                step, self._since_render = self._since_render, 0.0
                self._picture = self.render(step)
        return self._picture

    def arrived(self) -> None:
        """The ticker just stopped on it. If this show already had its stop (it stayed on
        the panel between two short screens), begin a new one; otherwise carry on, so a
        scene that scrolled in keeps going instead of changing."""
        import time

        if self._show_done:
            self._restart_flag = True
            self.advance(time.monotonic(), force=True)

    def hold_ended(self) -> None:
        """The ticker's stop on it is over: it scrolls on, and changes next time around."""
        self._show_done = True

    def start(self) -> None:
        """It's coming onto the panel (again): begin a new show."""

    def render(self, dt: float):
        """Advance by dt seconds and return the picture: a Frame (self.width x 32)."""
        raise NotImplementedError

    def keep_holding(self, elapsed: float) -> bool:
        """Whether the scroll should stay stopped on it, `elapsed` seconds in."""
        return elapsed < self.hold
