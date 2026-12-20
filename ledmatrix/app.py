"""Main loop: scrolls all screens past as one continuous ticker."""

from __future__ import annotations

import sys
import threading
import time
from datetime import datetime
from typing import Callable, Protocol

from .alerts import Alert, draw_alert, frame_key
from .canvas import Canvas, Frame
from .displays.base import Display
from .screens.base import Screen

MAX_SEGMENT_WIDTH = 4096  # widest content a single screen may draw
INACTIVE_CHECK = 30.0     # seconds between schedule checks for a screen that's off right now

Slot = tuple[int, int]    # (screen index, the regular screen it belongs with)


class Overlay(Protocol):
    """Something shown instead of the ticker for a while, e.g. the start-up screen."""

    def render(self, frame: Frame, dt: float) -> bool:
        """Draw one frame. Return False when finished (the ticker takes over)."""


class Ticker:
    """Lays screens out side by side on an endless strip and scrolls it left.

    - Screens outside their schedule, or with nothing to show, take no space.
    - "Interleaved" screens (a live score, a weather warning) appear between every
      other screen while they have something to show.
    - A screen can raise a full-panel alert (Screen.pending_alert) that interrupts
      the scrolling for a few seconds.
    - A single screen that fits on the panel is shown still, centered.

    Drawing a screen pixel by pixel is slow on a Raspberry Pi, so screens are drawn
    in a background thread (draw_next) only when their content may have changed:
    new data, or every few seconds while on the panel for clock labels like
    "IN 5 MIN". Each frame just copies the finished pictures (render), which is fast.
    """

    SPEED_EASE = 0.35     # seconds to settle into a new screen's speed
    REDRAW_SHOWN = 5.0    # seconds between redraws of a screen on the panel (clock labels)
    REDRAW_HIDDEN = 60.0  # ... and of the others (they're redrawn as new data arrives)
    MAX_STEP = 0.05       # seconds; after a slow frame, slow down instead of jumping ahead
    SCHEDULE_EVERY = 1.0  # seconds between schedule checks

    def __init__(self, screens: list[Screen], height: int, speed: float = 20.0, gap: int = 32):
        self.screens = screens
        self.speed = speed           # default speed for screens that don't set their own
        self.gap = gap
        # Scroll position = which slot is at the left edge + how far into it. Keeping
        # it relative to that screen means other screens changing width (new data, a
        # logo loading, a screen showing up or hiding) never shift what's on the panel.
        self._anchor: Slot | None = None
        self._pos = 0.0
        self._current_speed = speed
        self._target_speed = speed
        # Each screen's finished picture. The drawing thread replaces a whole Frame at
        # once, so a frame never shows a half-drawn screen.
        self._images: list[Frame] = [Frame(0, height) for _ in screens]
        self._drawn_at: list[float | None] = [None] * len(screens)   # time.monotonic()
        self._drawn_version: list = [None] * len(screens)
        self._scratch = Canvas(MAX_SEGMENT_WIDTH, height)            # drawing thread only
        self._on_panel: set[int] = set()   # screens on the panel now, plus the next one
        self._active = [True] * len(screens)
        self._since_schedule = self.SCHEDULE_EVERY
        self._alert: Alert | None = None
        self._alert_time = 0.0
        self._alert_key: tuple | None = None
        self._alert_frame: Frame | None = None

    def show_alert(self, alert: Alert) -> None:
        """Interrupt the ticker with a full-panel alert."""
        self._alert, self._alert_time, self._alert_key = alert, 0.0, None

    # -- drawing (background thread) ---------------------------------------

    def _due(self, i: int, now: float) -> int:
        """How urgently screen i needs drawing: 0 = not at all, higher = sooner."""
        if not self._active[i]:
            return 0
        on_panel = i in self._on_panel
        if self._drawn_at[i] is None:
            return 4 if on_panel else 3
        if self.screens[i].content_version() != self._drawn_version[i]:
            return 2 if on_panel else 1
        limit = self.REDRAW_SHOWN if on_panel else self.REDRAW_HIDDEN
        return 1 if now - self._drawn_at[i] >= limit else 0

    def draw_next(self) -> bool:
        """Draw the screen that most needs it, if any. Returns False if none did."""
        now = time.monotonic()
        urgency = [self._due(i, now) for i in range(len(self.screens))]
        if not urgency or max(urgency) == 0:
            return False
        self._redraw(urgency.index(max(urgency)), now)
        return True

    def draw_all(self) -> None:
        """Draw every screen that needs it, right now (tests, one-off renders)."""
        while self.draw_next():
            pass

    def _redraw(self, i: int, now: float) -> None:
        screen = self.screens[i]
        version = screen.content_version()   # read first: data arriving mid-draw redraws again
        buf = self._scratch
        buf.clear()
        try:
            width = min(screen.draw(buf), buf.width)
            self._images[i] = buf.to_frame(width)
        except Exception as exc:              # a bug in one screen: keep its last picture
            screen.last_error = exc
        self._drawn_at[i], self._drawn_version[i] = now, version

    # -- every frame -------------------------------------------------------

    def _slots(self, images: list[Frame]) -> list[Slot]:
        """Scroll order: every regular screen in turn, with interleaved screens
        (live scores, warnings) placed before each one."""
        shown = [i for i, img in enumerate(images) if img.width > 0 and self._active[i]]
        regular = [i for i in shown if not self.screens[i].interleave]
        extra = [i for i in shown if self.screens[i].interleave]
        if not regular:
            return [(i, i) for i in extra]
        return [slot for r in regular for slot in [(e, r) for e in extra] + [(r, r)]]

    def render(self, frame: Frame, dt: float) -> None:
        if not self.screens:
            frame.clear()
            return
        # Which screens are on right now (checked once a second).
        self._since_schedule += dt
        if self._since_schedule >= self.SCHEDULE_EVERY:
            now = datetime.now()
            self._active = [s.active(now) for s in self.screens]
            self._since_schedule = 0.0

        # A full-panel alert interrupts everything (the scroll waits where it was).
        if self._alert is None:
            for s, on in zip(self.screens, self._active):
                if s.pending_alert is not None:
                    alert, s.pending_alert = s.pending_alert, None
                    if on:
                        self.show_alert(alert)
                        break
        if self._alert is not None:
            key = frame_key(self._alert, self._alert_time, frame.width)
            if key != self._alert_key or self._alert_frame is None:  # flashing: just 2 looks
                canvas = Canvas(frame.width, frame.height)
                draw_alert(canvas, self._alert, self._alert_time)
                self._alert_frame, self._alert_key = canvas.to_frame(), key
            frame.copy_from(self._alert_frame)
            self._alert_time += dt
            if self._alert_time >= self._alert.seconds:
                self._alert = None
            return

        images = list(self._images)   # this frame's pictures, even if one is redrawn meanwhile
        frame.clear()
        slots = self._slots(images)
        if not slots:
            self._on_panel = set()
            return
        if len(slots) == 1 and images[slots[0][0]].width <= frame.width:
            i = slots[0][0]
            frame.paste(images[i], (frame.width - images[i].width) // 2)
            self._on_panel = {i}
            return

        # Ease toward the speed of whichever screen is under the middle of the panel.
        dt = min(dt, self.MAX_STEP)
        k = min(1.0, dt / self.SPEED_EASE)
        self._current_speed += (self._target_speed - self._current_speed) * k

        if self._anchor not in slots:  # the screen at the left edge just went away
            owner = self._anchor[1] if self._anchor else -1
            following = [s for s in slots if s[1] > owner] or slots
            self._anchor, self._pos = following[0], 0.0
        self._pos += self._current_speed * dt
        n = slots.index(self._anchor)
        while self._pos >= images[slots[n][0]].width + self.gap:  # scrolled fully off
            self._pos -= images[slots[n][0]].width + self.gap
            n = (n + 1) % len(slots)
        self._anchor = slots[n]

        x = -round(self._pos)
        middle = frame.width // 2
        on_panel = set()
        while x < frame.width:  # screens follow each other and wrap around seamlessly
            i = slots[n][0]
            img = images[i]
            frame.paste(img, x)
            on_panel.add(i)
            if x <= middle < x + img.width:
                self._target_speed = self.screens[i].speed or self.speed
            x += img.width + self.gap
            n = (n + 1) % len(slots)
        on_panel.add(slots[n][0])     # the next one to come on: keep it fresh too
        self._on_panel = on_panel


class App:
    def __init__(
        self,
        display: Display,
        screens: list[Screen],
        fps: int = 60,
        speed: float = 20.0,
        gap: int = 32,
    ):
        self.display = display
        # Never make more frames than the display can show (the terminal simulator
        # tops out around 30); skipped frames make scrolling judder side to side.
        self.fps = min(fps, display.max_fps) if display.max_fps else fps
        self.canvas = Frame(display.width, display.height)
        self.frame = Frame(display.width, display.height)    # last finished frame (web preview)
        self.measured_fps = 0.0
        self.started = time.time()
        self._stop = threading.Event()
        self._generation = threading.Event()   # set to stop the current screens' data threads
        self.wake = threading.Event()          # set to run on_second() on the next frame
        self.overlay: Overlay | None = None    # shown instead of the ticker (start-up screen)
        self.network_epoch = 0                 # +1 each time the network comes back
        self.screens: list[Screen] = []
        self.ticker = Ticker([], display.height, speed, gap)
        self.set_screens(screens, speed, gap)

    # -- screens -----------------------------------------------------------

    def set_screens(self, screens: list[Screen], speed: float | None = None, gap: int | None = None) -> None:
        """Swap in a new set of screens (after a settings change) without restarting."""
        self._generation.set()                 # stop the old screens' data threads
        self._generation = stop = threading.Event()
        speed = self.ticker.speed if speed is None else speed
        gap = self.ticker.gap if gap is None else gap
        self.screens = screens
        self.ticker = Ticker(screens, self.display.height, speed, gap)
        for s in screens:
            s.app = self  # type: ignore[attr-defined]  # e.g. the status screen reads app health
            if s.refresh_interval > 0:
                threading.Thread(target=self._refresh_loop, args=(s, stop), daemon=True).start()
        threading.Thread(target=self._draw_loop, args=(self.ticker, stop), daemon=True).start()

    def _draw_loop(self, ticker: Ticker, stop: threading.Event) -> None:
        """Draw screens in the background as their content changes, so a slow draw
        (a wide screen on a Raspberry Pi) never holds up the scrolling."""
        while not (stop.is_set() or self._stop.is_set()):
            if not ticker.draw_next():
                stop.wait(0.1)

    def _refresh_loop(self, screen: Screen, stop: threading.Event) -> None:
        """Fetch a screen's data in the background so rendering never stalls. Screens
        outside their schedule don't fetch at all (saves API requests)."""
        while not (stop.is_set() or self._stop.is_set()):
            if not screen.active():
                stop.wait(INACTIVE_CHECK)
                continue
            try:
                screen.update_data()
                screen.last_error = None
                screen.last_update = datetime.now()
                failed, wait = False, screen.refresh_interval
            except Exception as exc:  # network down, API error, etc.
                screen.last_error = exc
                failed, wait = True, min(60.0, screen.refresh_interval)  # retry sooner
            screen.last_try = time.monotonic()
            screen.data_version += 1                       # redraw it with the new data
            if failed:
                self._wait_retry(stop, wait)
            else:
                stop.wait(wait)

    def _wait_retry(self, stop: threading.Event, seconds: float) -> None:
        """Wait before trying a failed update again, but go right away if the network
        comes back meanwhile (just after start-up, or after a Wi-Fi change)."""
        epoch, end = self.network_epoch, time.monotonic() + seconds
        while not (stop.is_set() or self._stop.is_set()):
            left = end - time.monotonic()
            if left <= 0 or self.network_epoch != epoch:
                return
            stop.wait(min(1.0, left))

    # -- main loop ---------------------------------------------------------

    def run(self, run_for: float | None = None, on_second: Callable[[], None] | None = None) -> None:
        """Run until Ctrl+C (or for `run_for` seconds). on_second() is called about once
        a second from the main loop (settings reload, dimming, ...), and on the next
        frame whenever `wake` is set (a change from the web page)."""
        frame_time = 1.0 / self.fps
        # Python runs one thread at a time; hand over more often (default 5 ms) so a
        # screen being drawn in the background never makes a frame late.
        sys.setswitchinterval(0.001)
        start = next_frame = last_second = time.perf_counter()
        frames = 0
        self.display.open()
        try:
            while not self._stop.is_set():
                now = time.perf_counter()
                if run_for is not None and now - start >= run_for:
                    break
                if now - last_second >= 1.0 or self.wake.is_set():
                    if now - last_second >= 1.0:
                        self.measured_fps = frames / (now - last_second)
                        frames, last_second = 0, now
                    self.wake.clear()
                    if on_second:
                        on_second()

                # Every frame moves the scroll by exactly one frame's worth, so the
                # motion is even; frames are then paced to a steady clock.
                overlay = self.overlay
                if overlay is not None and not overlay.render(self.canvas, frame_time):
                    self.overlay = overlay = None
                if overlay is None:
                    self.ticker.render(self.canvas, frame_time)
                self.display.show(self.canvas)
                self.canvas, self.frame = self.frame, self.canvas   # keep the finished frame
                frames += 1

                next_frame += frame_time
                sleep_for = next_frame - time.perf_counter()
                if sleep_for > 0:
                    time.sleep(sleep_for)
                elif sleep_for < -0.25:          # fell far behind (busy PC): start fresh
                    next_frame = time.perf_counter()
        except KeyboardInterrupt:
            pass
        finally:
            self._stop.set()
            self._generation.set()
            self.display.close()

    def stop(self) -> None:
        self._stop.set()
