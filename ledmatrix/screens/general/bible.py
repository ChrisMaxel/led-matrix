"""Bible verse of the day, from the Bible App (YouVersion).

    [Bible]  ISAIAH 26:3   VERSE OF THE DAY
    [ logo]  You will keep in perfect peace those whose minds are steadfast, ...

The reference on top and the whole verse on one line underneath, in the larger
font, so it reads like a sentence as it scrolls past.
"""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...drawn_logos import bible as bible_logo
from ...fonts import FONT_TEXT, TWO_LINES, plain
from ...logos import custom_logo, draw_logo
from ...sources import bible
from ..base import Screen

GOLD: Color = (255, 200, 80)
WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)


class BibleVerseScreen(Screen):
    refresh_interval = 3600.0    # the verse changes once a day

    def __init__(self, version: str = "NIV", icon: str = ""):
        """version: translation for the backup source. icon: your own logo PNG
        (a file name in assets/icons/) instead of the built-in one."""
        self.version = version
        self.icon = icon
        self.verse: bible.Verse | None = None
        self._logo = None

    def update_data(self) -> None:
        if self._logo is None and self.icon:
            self._logo = custom_logo(self.icon)
        self.verse = bible.verse_of_the_day(self.version)

    def draw(self, canvas: Canvas) -> int:
        if self.verse is None:
            return self.draw_status(canvas, "VERSE OF THE DAY")
        x = draw_logo(canvas, self._logo or bible_logo(), 0, 1) + 6
        w0 = canvas.draw_text(plain(self.verse.reference).upper(), x, TWO_LINES[0], GOLD, FONT_TEXT)
        w0 += canvas.draw_text("   VERSE OF THE DAY", x + w0, TWO_LINES[0], LABEL, FONT_TEXT)
        w1 = canvas.draw_text(plain(self.verse.text), x, TWO_LINES[1], WHITE, FONT_TEXT)
        return x + max(w0, w1)
