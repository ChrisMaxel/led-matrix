"""Shown instead of every other screen while the Pi runs its Wi-Fi setup network. It
holds still, so the address is easy to read and type. On three or more panels it's in
the big font:

    WI-FI SETUP                       (or WRONG PASSWORD, in red)
    JOIN WI-FI  LED-MATRIX-SETUP
    THEN OPEN   http://10.42.0.1:8080

On two panels the small font fits it on four lines (JOIN LED-MATRIX-SETUP / THEN OPEN
/ the address); on one panel it scrolls by in the big font.
"""

from __future__ import annotations

from ... import wifi
from ...canvas import Canvas, Color
from ...fonts import FONT_5X7, FONT_MEDIUM, THREE_LINES
from ..base import Screen

TITLE: Color = (255, 160, 0)
LABEL: Color = (150, 150, 150)
VALUE: Color = (0, 200, 255)
BAD: Color = (255, 70, 70)

ROWS = (0, 8, 16, 24)       # top of each line in the small font (7 rows tall)
LABEL_GAP = 6               # pixels between "JOIN" and the network name


class WifiSetupScreen(Screen):
    refresh_interval = 2.0     # follows the join as it happens; reads memory only, no network calls

    def __init__(self, port: int, width: int = 128):
        self.port = port
        self.width = width
        self.info = wifi.panel_info()

    def update_data(self) -> None:
        self.info = wifi.panel_info()

    def url(self) -> str:
        return f"http://{self.info['address']}" + ("" if self.port == 80 else f":{self.port}")

    def lines(self, big: bool) -> list[tuple[str, str, Color]]:
        """(label, text, text color) for each line: three in the big font, four in the small."""
        info = self.info
        if info["connecting"]:
            return [("", "JOINING WI-FI", TITLE), ("", info["connecting"].upper()[:21], VALUE),
                    ("", "PLEASE WAIT...", LABEL)]
        title, color = ("WI-FI SETUP", TITLE)
        if info["error"]:
            title, color = ("WRONG PASSWORD" if "PASSWORD" in info["error"] else "COULDN'T JOIN"), BAD
        if big:
            return [("", title, color), ("JOIN WI-FI", info["ssid"].upper(), VALUE), ("THEN OPEN", self.url(), VALUE)]
        return [("", title, color), ("JOIN", info["ssid"].upper(), VALUE),
                ("", "THEN OPEN", LABEL), ("", self.url(), VALUE)]

    @staticmethod
    def _layout(lines, font, gap: int) -> tuple[int, int]:
        """(where the values start, the widest line) for these lines in this font."""
        label_w = max(font.text_width(lab) for lab, _, _ in lines)
        label_w = label_w + gap if label_w else 0
        return label_w, max((label_w if lab else 0) + font.text_width(text) for lab, text, _ in lines)

    def draw(self, canvas: Canvas) -> int:
        big = self.lines(big=True)
        label_w, width = self._layout(big, FONT_MEDIUM, 7)
        if width <= self.width:                       # three or more panels: big and still
            return self._draw(canvas, big, FONT_MEDIUM, THREE_LINES, label_w)
        small = self.lines(big=False)
        label_w, width = self._layout(small, FONT_5X7, LABEL_GAP)
        if width <= self.width:                       # two panels: small and still
            return self._draw(canvas, small, FONT_5X7, ROWS, label_w)
        label_w, _ = self._layout(big, FONT_MEDIUM, 7)
        return self._draw(canvas, big, FONT_MEDIUM, THREE_LINES, label_w)   # one panel: it scrolls

    @staticmethod
    def _draw(canvas: Canvas, lines, font, rows, label_w: int) -> int:
        w = 0
        for (lab, text, color), y in zip(lines, rows):
            x = 0
            if lab:
                canvas.draw_text(lab, 0, y, LABEL, font)
                x = label_w
            w = max(w, x + canvas.draw_text(text, x, y, color, font))
        return w
