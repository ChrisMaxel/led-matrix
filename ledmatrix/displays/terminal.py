"""Terminal simulator: renders the LED matrix with ANSI true-color escapes."""

from __future__ import annotations

import os
import shutil
import sys
import time

from ..canvas import BLACK, Canvas, Color, Frame
from .base import Display

ESC = "\x1b["
RESET = ESC + "0m"
# "Synchronized output": the terminal waits for the whole frame before drawing it,
# so the top of the panel never shows a newer frame than the bottom. Terminals that
# don't support it simply ignore these codes.
SYNC_START, SYNC_END = ESC + "?2026h", ESC + "?2026l"

STYLES = ("auto", "led", "block", "ascii")


def _enable_windows_ansi() -> None:
    """Turn on ANSI escape handling in the Windows console."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # VT processing
    except Exception:
        pass


def _fg(c: Color) -> str:
    return f"{ESC}38;2;{c[0]};{c[1]};{c[2]}m"


def _bg(c: Color) -> str:
    return f"{ESC}48;2;{c[0]};{c[1]};{c[2]}m"


class TerminalDisplay(Display):
    """Draws the virtual panel in the terminal.

    Styles:
      led   - each LED is a round dot, two columns per pixel (most realistic)
      block - half-block characters, two pixels per character (compact)
      ascii - '#' and '.' with no color (for plain terminals / logs)
      auto  - led if the terminal is wide enough, otherwise block
    """

    def __init__(
        self,
        width: int = 64,
        height: int = 32,
        style: str = "led",
        off_color: Color = (30, 30, 30),       # off pixels in block view
        led_off_color: Color = (40, 40, 40),   # off dots in led view (drawn tiny)
        frame_color: Color = (90, 90, 90),
        show_status: bool = True,
        note: str = "",
        max_fps: float = 30.0,
    ):
        super().__init__(width, height)
        if style not in STYLES:
            raise ValueError(f"style must be one of {STYLES}")
        self.requested_style = style
        self.style = style
        self.off_color = off_color
        self.led_off_color = led_off_color
        self.frame_color = frame_color
        self.show_status = show_status
        self.note = note
        self._out = sys.stdout
        self._last_size = None
        self._frame_times: list[float] = []
        # A terminal can't redraw thousands of colored characters 60 times a second;
        # the app runs at this rate instead (see Display.max_fps), so the terminal
        # doesn't fall behind and every frame moves the same distance.
        self.max_fps = max_fps or None

    # -- lifecycle ---------------------------------------------------------

    def open(self) -> None:
        _enable_windows_ansi()
        try:
            self._out.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
        if self.style == "auto":
            cols = shutil.get_terminal_size().columns
            self.style = "led" if cols >= self.width * 2 + 3 else "block"
        # Alternate screen buffer + hidden cursor, so we don't trash scrollback.
        self._out.write(ESC + "?1049h" + ESC + "?25l" + ESC + "2J")
        self._out.flush()

    def close(self) -> None:
        self._out.write(RESET + ESC + "?25h" + ESC + "?1049l")
        self._out.flush()

    # -- rendering ---------------------------------------------------------

    def show(self, frame: Frame) -> None:
        size = shutil.get_terminal_size()
        if size != self._last_size:
            self._last_size = size
            self._out.write(ESC + "2J")  # clear leftovers after a resize

        needed = self._needed_columns()
        if size.columns < needed:
            msg = (f"Terminal is {size.columns} columns wide; the {self.width}x{self.height} "
                   f"LED matrix needs {needed}. Zoom out with Ctrl + minus (or maximize the "
                   f"window) until it appears.")
            self._out.write(ESC + "H" + msg + ESC + "J")
            self._out.flush()
            return

        canvas = Canvas(frame.width, frame.height)
        canvas.pixels = frame.pixels   # once: the views below read it row by row
        if self.dim < 1.0:  # dimmed: show the colors darker, like the real panel
            k = self.dim
            dimmed = Canvas(canvas.width, canvas.height)
            dimmed.pixels = [[(round(r * k), round(g * k), round(b * k)) for r, g, b in row]
                             for row in canvas.pixels]
            canvas = dimmed

        if self.style == "led":
            # Full spacing (2 columns per LED) when it fits, else 1 column per LED.
            spaced = size.columns >= self.width * 2 + 3
            self._view_label = "led" if spaced else "led compact"
            lines = self._render_led(canvas, spaced)
        elif self.style == "block":
            lines = self._render_block(canvas)
        else:
            lines = self._render_ascii(canvas)

        if self.show_status:
            lines.append(self._status_line())

        # Home the cursor and overwrite in place (no clearing = no flicker), as one
        # synchronized frame.
        frame = ESC + "H" + "\n".join(line + ESC + "K" for line in lines)
        self._out.write(SYNC_START + frame + SYNC_END)
        self._out.flush()

    def _needed_columns(self) -> int:
        return self.width + 2  # minimum; led style uses extra spacing when it fits

    def _px(self, c: Color) -> Color:
        return self.off_color if c == BLACK else c

    def _frame(self, inner_width: int, rows: list[str]) -> list[str]:
        f = _fg(self.frame_color)
        top = f + "╭" + "─" * inner_width + "╮" + RESET
        bottom = f + "╰" + "─" * inner_width + "╯" + RESET
        return [top] + [f + "│" + r + RESET + f + "│" + RESET for r in rows] + [bottom]

    def _render_led(self, canvas: Canvas, spaced: bool = True) -> list[str]:
        # Lit LEDs are big dots; off LEDs are tiny, very dark dots so they
        # don't compete with the content.
        pad = " " if spaced else ""
        on_dot, off_dot = "●" + pad, "·" + pad
        rows = []
        for y in range(canvas.height):
            parts = [_bg(BLACK), pad]
            last = None
            for c in canvas.pixels[y]:
                if c == BLACK:
                    c, dot = self.led_off_color, off_dot
                else:
                    dot = on_dot
                if c != last:
                    parts.append(_fg(c))
                    last = c
                parts.append(dot)
            rows.append("".join(parts))
        inner = canvas.width * 2 + 1 if spaced else canvas.width
        return self._frame(inner, rows)

    def _render_block(self, canvas: Canvas) -> list[str]:
        rows = []
        for y in range(0, canvas.height, 2):
            top_row = canvas.pixels[y]
            bottom_row = canvas.pixels[y + 1] if y + 1 < canvas.height else [BLACK] * canvas.width
            parts = []
            last = None
            for top, bottom in zip(top_row, bottom_row):
                pair = (self._px(top), self._px(bottom))
                if pair != last:
                    parts.append(_fg(pair[0]) + _bg(pair[1]))
                    last = pair
                parts.append("▀")
            rows.append("".join(parts))
        return self._frame(canvas.width, rows)

    def _render_ascii(self, canvas: Canvas) -> list[str]:
        rows = ["".join("." if c == BLACK else "#" for c in row) for row in canvas.pixels]
        border = "+" + "-" * canvas.width + "+"
        return [border] + ["|" + r + "|" for r in rows] + [border]

    def _status_line(self) -> str:
        now = time.perf_counter()
        self._frame_times.append(now)
        self._frame_times = [t for t in self._frame_times if now - t <= 1.0]
        fps = len(self._frame_times)
        label = getattr(self, "_view_label", self.style)
        text = f" {self.width}x{self.height} panel | {label} view | {fps:2d} fps | Ctrl+C to quit"
        if self.note:
            text += " | " + _fg((230, 170, 0)) + self.note
        return _fg((120, 120, 120)) + text + RESET
