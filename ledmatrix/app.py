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
    - Animated screens (pixel art, the race, the live scoreboard) get a new picture every
      frame, and the scroll stops while one fills the panel (AnimatedScreen.hold).
    - "Between" screens (the short pixel-art break) come after every other screen.
    - During the fun-only times (fun_only), only the fun screens show.

    Drawing a screen pixel by pixel is slow on a Raspberry Pi, so screens are drawn
    in a background thread (draw_next) only when their content may have changed:
    new data, or every few seconds while on the panel for clock labels like
    "IN 5 MIN". Each frame just copies the finished pictures (render), which is fast.
    """

    SPEED_EASE = 0.35     # seconds to settle into a new screen's speed
    REDRAW_SHOWN = 20.0   # seconds between redraws of a screen on the panel (clock labels like
                          # "IN 5 MIN"); screens that tick faster set redraw_every
    REDRAW_HIDDEN = 60.0  # ... and of the others (they're redrawn as new data arrives)
    MAX_STEP = 0.05       # seconds; after a slow frame, slow down instead of jumping ahead
    SCHEDULE_EVERY = 1.0  # seconds between schedule checks

    ALERT_REPEAT = 30.0   # seconds: the same alert from two screens (team + scoreboard) flashes once

    def __init__(self, screens: list[Screen], height: int, speed: float = 20.0, gap: int = 32,
                 width: int = 0):
        self.screens = screens
        self.speed = speed           # default speed for screens that don't set their own
        self.gap = gap
        self.width = width
        for s in screens:
            if width:
                s.panel_width = width
        self.fun_only = False        # the fun-only times are on: only fun screens show
        self.spotlight: Screen | None = None   # one animation kept on the panel (Play page)
        self.spotlight_until: float | None = None   # time.monotonic() it ends; None = until stopped
        self._hold_left: Slot | None = None   # the animated slot the scroll is stopped on
        self._held: Slot | None = None        # ... and the one it already stopped on this time by
        self._hold_time = 0.0
        self._jump: Screen | None = None      # bring this screen onto the panel next frame
        self._inserted: Slot | None = None     # ... slotted in out of turn, until it's gone by
        self._inserted_after: Slot | None = None
        self._live: dict[int, Frame] = {}     # animated screens' pictures for this frame
        self._last_alert: tuple[tuple, float] = ((), -1e9)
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
        key, now = (alert.title, alert.subtitle), time.monotonic()
        if key == self._last_alert[0] and now - self._last_alert[1] < self.ALERT_REPEAT:
            return
        self._last_alert = (key, now)
        self._alert, self._alert_time, self._alert_key = alert, 0.0, None

    def jump_to(self, screen: Screen) -> None:
        """Bring a screen onto the panel right away (the pet after feeding it, a race)."""
        self._jump = screen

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
        limit = (self.screens[i].redraw_every or self.REDRAW_SHOWN) if on_panel else self.REDRAW_HIDDEN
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
            report(f"drawing {type(screen).__name__}", exc)
        self._drawn_at[i], self._drawn_version[i] = now, version

    # -- every frame -------------------------------------------------------

    def _bring_on(self, screen: Screen, slots: list[Slot], images: list[Frame]) -> list[Slot]:
        """Put a screen on the panel now (a button on the Play page). One that stops (the
        race, pixel art) comes straight on; one that moves with the scroll (the dog, the
        train) is slotted in right after what's showing and rolls in from the right, even
        when it isn't its turn."""
        if screen not in self.screens:
            return slots
        i = self.screens.index(screen)
        if images[i].width <= 0 or not self._active[i]:
            return slots
        if screen.animated and screen.holds:
            target = next((s for s in slots if s[0] == i), None)
            if target is None:
                self._inserted, self._inserted_after = (i, -2), self._anchor
                slots = self._insert(slots, self._anchor)
                target = self._inserted
            self._anchor, self._held = target, None
            if not self._start_hold(target):
                self._pos, self._hold_left = 0.0, None
            return slots
        # Moves with the scroll: right after the screen at the left edge, entering from the right.
        current = self._anchor if self._anchor in slots else slots[0]
        self._inserted, self._inserted_after = (i, -2), current
        slots = self._insert(slots, current)
        self._anchor, self._hold_left, self._held = current, None, None
        shown = images[current[0]].width
        self._pos = float(max(0, shown + self.gap - self.width)) if self.width else 0.0
        return slots

    def _insert(self, slots: list[Slot], after: Slot | None) -> list[Slot]:
        """slots with the screen being brought on (self._inserted) placed after `after`."""
        if self._inserted is None or self._inserted in slots:
            return slots
        at = slots.index(after) + 1 if after in slots else 0
        return slots[:at] + [self._inserted] + slots[at:]

    def _slots(self, images: list[Frame]) -> list[Slot]:
        """Scroll order: every regular screen in turn, with interleaved screens
        (live scores, warnings) placed before each one and the between screen (a short
        pixel-art break) after each one that isn't fun already."""
        shown = [i for i, img in enumerate(images) if img.width > 0 and self._active[i]]
        regular = [i for i in shown if not (self.screens[i].interleave or self.screens[i].between)]
        extra = [i for i in shown if self.screens[i].interleave]
        between = [i for i in shown if self.screens[i].between and not self.screens[i].interleave]
        if not regular:
            return [(i, i) for i in extra]
        slots = []
        for n, r in enumerate(regular, 1):
            slots += [(e, r) for e in extra] + [(r, r)]
            if self.screens[r].fun:
                continue
            # One break per gap: the first whose turn it is (the dog every 3 screens, ...).
            due = [b for b in between if n % max(1, self.screens[b].between_every) == 0]
            if due:
                slots.append((due[(n // max(1, self.screens[due[0]].between_every)) % len(due)], r))
        return slots

    def _picture(self, i: int, images: list[Frame], dt: float) -> Frame:
        """Screen i's picture for this frame: an animated screen's latest one (made in the
        background by App's animation thread), else its drawn one."""
        screen = self.screens[i]
        if not screen.animated:
            return images[i]
        pic = self._live.get(i)
        if pic is None:
            try:
                pic = screen.picture() or images[i]
            except Exception as exc:          # a bug in one animation: show its place empty
                screen.last_error = exc
                report(f"showing {type(screen).__name__}", exc)
                pic = images[i]
            self._live[i] = pic
        return pic

    def animate_next(self) -> bool:
        """Make the next picture of every animated screen on the panel that's due one
        (App's animation thread). Returns False if none was."""
        now = time.monotonic()
        made = False
        for s in self.screens + ([self.spotlight] if self.spotlight is not None else []):
            if s.animated and s.on_panel(now):
                try:
                    made = s.advance(now) or made
                except Exception as exc:      # a broken animation: leave its last picture
                    s.last_error = exc
                    report(f"animating {type(s).__name__}", exc)
        return made

    def all_drawn(self) -> bool:
        """Every screen that's on has been drawn with its latest data (start-up screen)."""
        return all(not on or (self._drawn_at[i] is not None
                              and self._drawn_version[i] == self.screens[i].content_version())
                   for i, on in enumerate(self._active))

    def _start_hold(self, slot: Slot) -> bool:
        """The scroll brought slot's main part to the left edge: stop there if it stops."""
        screen = self.screens[slot[0]]
        if screen.animated and screen.holds:
            self._hold_left, self._hold_time, self._pos = slot, 0.0, float(screen.lead_in)
            self._held = slot
            try:
                screen.arrived()
            except Exception as exc:          # it couldn't start: don't stop on it
                screen.last_error = exc
                report(f"starting {type(screen).__name__}", exc)
                self._hold_left = None
            return True
        return False

    def _holding_on(self, screen: Screen) -> bool:
        try:
            return screen.keep_holding(self._hold_time)
        except Exception as exc:
            screen.last_error = exc
            report(f"showing {type(screen).__name__}", exc)
            return False

    def recover(self, exc: BaseException) -> None:
        """A frame failed: move on from whatever the scroll was stopped on."""
        self._hold_left, self._alert, self._jump = None, None, None

    def render(self, frame: Frame, dt: float) -> None:
        if not self.screens:
            frame.clear()
            return
        self._live = {}
        # Which screens are on right now (checked once a second).
        self._since_schedule += dt
        if self._since_schedule >= self.SCHEDULE_EVERY:
            now = datetime.now()
            self._active = [s.active(now) and (s.fun or not self.fun_only)
                            and (self.fun_only or not s.only_fun_times) for s in self.screens]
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

        sp = self.spotlight
        if sp is not None:            # one animation kept on the panel for a while
            if self.spotlight_until is not None and time.monotonic() >= self.spotlight_until:
                self.spotlight = None
            else:
                frame.clear()
                frame.paste(sp.picture(), -sp.lead_in)
                self._on_panel = set()
                return

        images = list(self._images)   # this frame's pictures, even if one is redrawn meanwhile
        frame.clear()
        slots = self._slots(images)
        if self._inserted is not None:
            slots = self._insert(slots, self._inserted_after)
        if not slots:
            self._on_panel = set()
            return
        if len(slots) == 1 and images[slots[0][0]].width <= frame.width:
            i = slots[0][0]
            pic = self._picture(i, images, dt)
            frame.paste(pic, (frame.width - pic.width) // 2)
            self._on_panel = {i}
            self._jump = None
            return

        # Ease toward the speed of whichever screen is under the middle of the panel.
        dt = min(dt, self.MAX_STEP)
        k = min(1.0, dt / self.SPEED_EASE)
        self._current_speed += (self._target_speed - self._current_speed) * k

        if self._jump is not None:            # e.g. "All aboard!" on the Play page
            jump, self._jump = self._jump, None
            slots = self._bring_on(jump, slots, images)
        if self._anchor not in slots:  # the screen at the left edge just went away
            owner = self._anchor[1] if self._anchor else -1
            following = [s for s in slots if s[1] > owner] or slots
            self._anchor, self._pos, self._hold_left = following[0], 0.0, None
        n = slots.index(self._anchor)
        if self._hold_left == self._anchor:   # stopped on an animated screen
            self._hold_time += dt
            screen = self.screens[self._anchor[0]]
            if not self._holding_on(screen):
                self._hold_left = None
                screen.hold_ended()
        else:
            self._hold_left = None
            self._pos += self._current_speed * dt
            while self._pos >= images[slots[n][0]].width + self.gap:  # scrolled fully off
                self._pos -= images[slots[n][0]].width + self.gap
                if slots[n] == self._inserted:
                    self._inserted = None              # it's been by: back to the usual order
                n = (n + 1) % len(slots)
                self._held = None
            # An animated screen's main part (after its lead-in) just reached the left edge.
            screen = self.screens[slots[n][0]]
            if screen.animated and self._held != slots[n] and self._pos >= screen.lead_in:
                self._start_hold(slots[n])
        self._anchor = slots[n]

        x = -round(self._pos)
        middle = frame.width // 2
        on_panel = set()
        while x < frame.width:  # screens follow each other and wrap around seamlessly
            i = slots[n][0]
            self.screens[i].at_x = x               # where it is (for things that move across the panel)
            self.screens[i].scroll_speed = self._current_speed
            img = self._picture(i, images, dt)
            frame.paste(img, x)
            on_panel.add(i)
            if x <= middle < x + img.width:
                own = self.screens[i].speed
                self._target_speed = own if isinstance(own, (int, float)) and own > 0 else self.speed
            x += img.width + self.gap
            n = (n + 1) % len(slots)
        on_panel.add(slots[n][0])     # the next one to come on: keep it fresh too
        self._on_panel = on_panel


_reported: dict[str, float] = {}


def report(what: str, exc: BaseException) -> None:
    """Write an error with its details to the log (on the Pi: journalctl -u ledmatrix),
    at most once a minute for the same error. Quiet in the simulator, which draws in
    the terminal."""
    import traceback

    key = f"{what}: {type(exc).__name__}: {exc}"
    now = time.monotonic()
    if now - _reported.get(key, -1e9) < 60:
        return
    _reported[key] = now
    from . import crashlog

    crashlog.error(what, exc)                  # state/ledmatrix.log (the web page shows it)
    if not sys.stderr.isatty():
        print(f"[ledmatrix] error while {what}:", file=sys.stderr)
        traceback.print_exception(exc, file=sys.stderr)
        sys.stderr.flush()


class App:
    STARTING_UP = 180.0   # seconds after starting when a failed download is retried quickly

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
        self.started_mono = time.monotonic()
        self.screens: list[Screen] = []
        self.ticker = Ticker([], display.height, speed, gap, display.width)
        self.set_screens(screens, speed, gap)

    # -- screens -----------------------------------------------------------

    def set_screens(self, screens: list[Screen], speed: float | None = None, gap: int | None = None) -> None:
        """Swap in a new set of screens (after a settings change) without restarting."""
        self._generation.set()                 # stop the old screens' data threads
        self._generation = stop = threading.Event()
        speed = self.ticker.speed if speed is None else speed
        gap = self.ticker.gap if gap is None else gap
        old = self.ticker
        self.screens = screens
        self.ticker = Ticker(screens, self.display.height, speed, gap, self.display.width)
        self.ticker.fun_only = old.fun_only
        self.ticker.spotlight, self.ticker.spotlight_until = old.spotlight, old.spotlight_until
        for s in screens:
            s.app = self  # type: ignore[attr-defined]  # e.g. the status screen reads app health
            if s.refresh_interval > 0:
                threading.Thread(target=self._refresh_loop, args=(s, stop), daemon=True).start()
        threading.Thread(target=self._draw_loop, args=(self.ticker, stop), daemon=True).start()
        threading.Thread(target=self._animate_loop, args=(self.ticker, stop), daemon=True).start()

    def _draw_loop(self, ticker: Ticker, stop: threading.Event) -> None:
        """Draw screens in the background as their content changes, so a slow draw
        (a wide screen on a Raspberry Pi) never holds up the scrolling."""
        while not (stop.is_set() or self._stop.is_set()):
            if not ticker.draw_next():
                stop.wait(0.1)

    def _animate_loop(self, ticker: Ticker, stop: threading.Event) -> None:
        """Make the animated screens' pictures in the background, so the main loop only
        copies finished ones and the scroll stays smooth."""
        while not (stop.is_set() or self._stop.is_set()):
            if not ticker.animate_next():
                stop.wait(0.004)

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
                if time.monotonic() - self.started_mono < self.STARTING_UP:
                    wait = min(wait, 8.0)   # just switched on: the network is often a few seconds behind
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
                        try:
                            on_second()
                        except Exception as exc:     # never let a hiccup stop the panel
                            report("the once-a-second check", exc)

                # Every frame moves the scroll by exactly one frame's worth, so the
                # motion is even; frames are then paced to a steady clock.
                try:
                    overlay = self.overlay
                    if overlay is not None and not overlay.render(self.canvas, frame_time):
                        self.overlay = overlay = None
                    if overlay is None:
                        self.ticker.render(self.canvas, frame_time)
                except Exception as exc:             # a bug in one screen must never restart the ticker
                    report("drawing a frame", exc)
                    self.ticker.recover(exc)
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
