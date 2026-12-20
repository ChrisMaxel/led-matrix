"""The start-up screen: LED MATRIX, a small byline and a loading bar, centered between
two chip logos that power up, and under them a line that says what the app is waiting
for (Wi-Fi on the Pi, then each screen's first data).

    [chip]     LED MATRIX      [chip]
    [chip]   BY CHRIS MAXEL    [chip]
    [chip] [=========      ]   [chip]
           CONNECTING TO WI-FI...

On a single panel (64 wide) there's no room for the chips, so it's just the text.

The controller reports progress (set_progress) and says when it's done (finish); the
bar eases toward the progress it's given and never goes backward. Each frame only
copies prepared pictures and a few byte ranges, so it runs at full speed on a Pi.
"""

from __future__ import annotations

from . import logo as chip
from .canvas import Canvas, Color, Frame
from .fonts import FONT_3X5, FONT_5X7, FONT_TEXT, BitmapFont

TITLE = "LED MATRIX"
BYLINE = "BY CHRIS MAXEL"

# The logo and the bar share one gradient, left to right.
GRADIENT: tuple[Color, ...] = ((0, 200, 255), (120, 110, 255), (255, 70, 190))
BYLINE_COLOR: Color = (150, 150, 165)
STATUS_COLOR: Color = (115, 125, 145)
HIGHLIGHT_COLOR: Color = (0, 190, 255)
TRACK_COLOR: Color = (24, 26, 34)

# Rows on a 32-pixel panel.
TITLE_TOP, BYLINE_TOP, BAR_TOP, STATUS_TOP = 2, 14, 21, 26
BAR_H = 2
LOGO_Y = 1                     # the chips' top row (they're chip.SIZE square)
CHIP_GAP = 12                  # pixels between each chip and the text, at most

# Seconds.
CHIP_PINS = (0.05, 0.65)       # the chips' pins light one by one, around each chip
CHIP_LEDS = (0.45, 1.05)       # then its LEDs switch on in a diagonal wave
WIPE_AT, WIPE = 0.5, 0.7       # LED MATRIX sweeps in from the left (from 0 without the chip)
BYLINE_AT, BYLINE_FADE = 0.95, 0.5
BAR_AT = 1.35                  # the bar appears
SHINE_EVERY, SHINE_TIME = 3.0, 0.7
MIN_SECONDS = 3.5              # always shown at least this long, so it can be read
FADE_OUT = 0.45
EASE = 2.5            # how quickly the bar catches up with the progress (per second)


def _mix(a: Color, b: Color, k: float) -> Color:
    return tuple(round(x + (y - x) * k) for x, y in zip(a, b))  # type: ignore[return-value]


def _gradient(k: float) -> Color:
    """A color along GRADIENT, k from 0 (left) to 1 (right)."""
    k = max(0.0, min(1.0, k)) * (len(GRADIENT) - 1)
    i = min(int(k), len(GRADIENT) - 2)
    return _mix(GRADIENT[i], GRADIENT[i + 1], k - i)


def _table(k: float) -> bytes:
    """A bytes.translate table that scales every color byte by k."""
    return bytes(min(255, round(v * k)) for v in range(256))


def _fill(dst: Frame, x: int, y: int, w: int, h: int, color: Color) -> None:
    """A solid rectangle, written straight into the frame's bytes."""
    x0, x1 = max(0, x), min(dst.width, x + w)
    if x0 >= x1:
        return
    stride, run = dst.width * 3, bytes(color) * (x1 - x0)
    for yy in range(max(0, y), min(dst.height, y + h)):
        a = yy * stride + x0 * 3
        dst.rgb[a:a + len(run)] = run


def _copy(dst: Frame, src: Frame, x0: int, x1: int, y0: int, y1: int) -> None:
    """Copy the rectangle x0..x1, y0..y1 (end not included) from src to dst (same size)."""
    x0, x1 = max(0, x0), min(dst.width, x1)
    if x0 >= x1:
        return
    stride = dst.width * 3
    for y in range(max(0, y0), min(dst.height, y1)):
        a, b = y * stride + x0 * 3, y * stride + x1 * 3
        dst.rgb[a:b] = src.rgb[a:b]


class BootSplash:
    def __init__(self, width: int, height: int, byline: str = BYLINE):
        self.width, self.height = width, height
        self.t = 0.0
        self.progress = 0.0      # what the controller says
        self.shown = 0.0         # what the bar shows (eases toward progress)
        self.status, self.highlight = "", False
        self.done = False
        self._hold = 0.6         # seconds to keep the full bar up before fading out
        self._full_for = 0.0
        self._fade: float | None = None

        # The text block is centered; a chip sits on each side of it when there's room.
        between = width - 2 * (chip.SIZE + 3) - 4            # room left between two chips
        self.with_chip = between >= FONT_TEXT.text_width(TITLE, spacing=1)
        self.delay = 0.0 if self.with_chip else -WIPE_AT     # without the chips, the text starts at once
        self.font, spacing = self._title_font(between if self.with_chip else width)
        title_w = self.font.text_width(TITLE, spacing=spacing)
        self.title_x0 = (width - title_w) // 2
        self.title_x1 = self.title_x0 + title_w
        self.bar_w = min(title_w + 12, between if self.with_chip else width - 8)
        block_w = max(title_w, self.bar_w, FONT_3X5.text_width(byline))
        block_x0 = (width - block_w) // 2
        self.chips: list[tuple[int, bool]] = []               # (x, mirrored)
        self.col_x0, self.col_x1 = 0, width                   # copies of the text stay in here
        if self.with_chip:
            gap = max(2, min(CHIP_GAP, block_x0 - chip.SIZE - 2))
            left, right = block_x0 - gap - chip.SIZE, block_x0 + block_w + gap
            self.chips = [(left, False), (right, True)]
            self.col_x0, self.col_x1 = left + chip.SIZE, right
            off, on = Canvas(width, height), Canvas(width, height)
            for x, mirror in self.chips:
                chip.draw_body(off, x, LOGO_Y, mirror)
                chip.draw(on, x, LOGO_Y, mirror=mirror)
            self.chip_off, self.chip_on = off.to_frame(), on.to_frame()

        # The title in three looks (normal, shining, white for the sweep's edge).
        self.title_rows = (TITLE_TOP, TITLE_TOP + self.font.cap_height)
        canvas = Canvas(width, height)
        canvas.draw_text(TITLE, self.title_x0, TITLE_TOP - self.font.cap_top, (255, 255, 255), self.font,
                         spacing=spacing)
        looks = {"normal": Canvas(width, height), "shine": Canvas(width, height), "white": Canvas(width, height)}
        for y in range(height):
            for x in range(width):
                if canvas.pixels[y][x] != (0, 0, 0):
                    c = _gradient((x - self.title_x0) / max(1, title_w - 1))
                    looks["normal"].pixels[y][x] = c
                    looks["shine"].pixels[y][x] = _mix(c, (255, 255, 255), 0.7)
                    looks["white"].pixels[y][x] = (255, 255, 255)
        self.logo = {k: v.to_frame() for k, v in looks.items()}

        # The byline, and the bar's track and full fill.
        canvas = Canvas(width, height)
        bw = FONT_3X5.text_width(byline)
        canvas.draw_text(byline, (width - bw) // 2, BYLINE_TOP, BYLINE_COLOR, FONT_3X5)
        self.byline = canvas.to_frame()
        self._byline_faded: dict[int, Frame] = {}
        self.bar_x0 = (width - self.bar_w) // 2
        track, fill = Canvas(width, height), Canvas(width, height)
        track.fill_rect(self.bar_x0, BAR_TOP, self.bar_w, BAR_H, TRACK_COLOR)
        for i in range(self.bar_w):
            fill.fill_rect(self.bar_x0 + i, BAR_TOP, 1, BAR_H, _gradient(i / max(1, self.bar_w - 1)))
        self.track, self.fill = track.to_frame(), fill.to_frame()

        self._status_key: tuple | None = None
        self._status_frame = Frame(width, height)

    @staticmethod
    def _title_font(width: int) -> tuple[BitmapFont, int]:
        """The biggest look of the title that fits the panel."""
        for font, spacing in ((FONT_TEXT, 2), (FONT_TEXT, 1), (FONT_5X7, 1)):
            if font.text_width(TITLE, spacing=spacing) <= width - 4:
                return font, spacing
        return FONT_3X5, 1

    # -- what the controller tells it ----------------------------------------------

    def set_progress(self, fraction: float, status: str = "", highlight: bool = False) -> None:
        """fraction 0-1 (the bar never goes back); status: a short line under the bar.
        A status ending in "..." gets animated dots."""
        self.progress = max(self.progress, max(0.0, min(1.0, fraction)))
        self.status, self.highlight = status, highlight

    def finish(self, hold: float = 0.6) -> None:
        """Fill the bar, keep it up for `hold` seconds, then fade out."""
        self.progress, self.done, self._hold = 1.0, True, hold

    def abort(self) -> None:
        """Fade out now (the Wi-Fi setup instructions are taking over)."""
        self.done = True
        if self._fade is None:
            self._fade = 0.0

    @property
    def finished(self) -> bool:
        return self._fade is not None and self._fade >= FADE_OUT

    # -- every frame -----------------------------------------------------------------

    def render(self, frame: Frame, dt: float) -> bool:
        if self.finished:
            return False
        self.t += dt
        frame.clear()
        for x, mirror in self.chips:
            self._draw_chip(frame, self.t, x, mirror)
        t = self.t + self.delay
        top, bottom = self.title_rows

        # The title: sweeps in, then a shine passes over it now and then.
        if t < WIPE_AT:
            pass
        elif t < WIPE_AT + WIPE:
            k = 1 - (1 - (t - WIPE_AT) / WIPE) ** 3         # ease out
            edge = self.title_x0 + round((self.title_x1 - self.title_x0 + 2) * k)
            _copy(frame, self.logo["normal"], self.title_x0, edge - 1, top - 2, bottom + 2)
            _copy(frame, self.logo["white"], edge - 1, edge, top - 2, bottom + 2)
        else:
            _copy(frame, self.logo["normal"], self.col_x0, self.col_x1, top - 2, bottom + 2)
            since = (t - WIPE_AT - WIPE) % SHINE_EVERY
            if since < SHINE_TIME:
                span = self.title_x1 - self.title_x0 + 8
                x = self.title_x0 - 4 + round(span * since / SHINE_TIME)
                _copy(frame, self.logo["shine"], x - 2, x + 2, top - 2, bottom + 2)

        # The byline fades in.
        if t >= BYLINE_AT:
            level = min(8, int((t - BYLINE_AT) / BYLINE_FADE * 8) + 1)
            byline = self.byline
            if level < 8:
                if level not in self._byline_faded:
                    self._byline_faded[level] = Frame(self.width, self.height, self.byline.rgb.translate(_table(level / 8)))
                byline = self._byline_faded[level]
            _copy(frame, byline, self.col_x0, self.col_x1, BYLINE_TOP, BYLINE_TOP + 6)

        # The bar and the line under it.
        if t >= BAR_AT:
            self.shown += (self.progress - self.shown) * min(1.0, dt * EASE)
            if self.progress - self.shown < 0.002:
                self.shown = self.progress
            n = round(self.bar_w * self.shown)
            _copy(frame, self.track, self.bar_x0 + n, self.bar_x0 + self.bar_w, BAR_TOP, BAR_TOP + BAR_H)
            _copy(frame, self.fill, self.bar_x0, self.bar_x0 + n, BAR_TOP, BAR_TOP + BAR_H)
            if 0 < n < self.bar_w:                         # a bright head on the moving end
                stride, x = self.width * 3, self.bar_x0 + n - 1
                for y in range(BAR_TOP, BAR_TOP + BAR_H):
                    i = y * stride + x * 3
                    frame.rgb[i:i + 3] = b"\xff\xff\xff"
            self._draw_status(frame)

        # Finishing: hold the full bar, then fade everything out.
        if self.done and self._fade is None and self.shown >= 1.0 and self.t >= MIN_SECONDS:
            self._full_for += dt
            if self._full_for >= self._hold:
                self._fade = 0.0
        if self._fade is not None:
            self._fade += dt
            k = max(0.0, 1 - self._fade / FADE_OUT)
            frame.rgb[:] = frame.rgb.translate(_table(k))
        return True

    def _draw_chip(self, frame: Frame, t: float, x: int, mirror: bool) -> None:
        """A chip powering up: pins light around it, then the LEDs in a diagonal wave
        that keeps cycling through the rainbow. The right one is the left one's mirror."""
        y = LOGO_Y
        _copy(frame, self.chip_off, x, x + chip.SIZE, y, y + chip.SIZE)
        pins = chip.pins(mirror)
        start, end = CHIP_PINS
        lit = round(len(pins) * max(0.0, min(1.0, (t - start) / (end - start))))
        for px, py, pw, ph in pins[:lit]:
            _copy(frame, self.chip_on, x + px, x + px + pw, y + py, y + py + ph)
        start, end = CHIP_LEDS
        wave = 2 * (chip.LEDS - 1)
        for lx, ly, r, c in chip.leds(mirror):
            on_at = start + (r + c) / wave * (end - start - 0.15)
            if t < on_at:
                continue
            color = chip.led_color(r, c, t)
            k = min(1.0, (t - on_at) / 0.15)                # each LED fades up quickly
            if k < 1:
                color = (round(color[0] * k), round(color[1] * k), round(color[2] * k))
            _fill(frame, x + lx, y + ly, chip.LED_SIZE, chip.LED_SIZE, color)

    def _draw_status(self, frame: Frame) -> None:
        text = self.status
        dots = 0
        if text.endswith("..."):
            text, dots = text[:-3], int(self.t * 2.5) % 4
        key = (text, dots, self.highlight)
        if key != self._status_key:
            self._status_key = key
            canvas = Canvas(self.width, self.height)
            full = FONT_3X5.text_width(text + ("..." if dots or self.status.endswith("...") else ""))
            x = max(0, (self.width - full) // 2)
            color = HIGHLIGHT_COLOR if self.highlight else STATUS_COLOR
            canvas.draw_text(text + "." * dots, x, STATUS_TOP, color, FONT_3X5)
            self._status_frame = canvas.to_frame()
        _copy(frame, self._status_frame, 0, self.width, STATUS_TOP, STATUS_TOP + 5)
