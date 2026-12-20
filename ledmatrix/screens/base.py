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
