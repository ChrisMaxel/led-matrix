"""A plain text segment for the ticker."""

from __future__ import annotations

from ...canvas import Canvas, Color
from ...fonts import FONT_BIG, FONT_TEXT, BitmapFont
from ..base import Screen


class TextScreen(Screen):
    def __init__(
        self,
        text: str,
        color: Color = (0, 200, 255),
        font: BitmapFont | None = None,  # None = big font on 32-pixel-tall panels
    ):
        self.text = text
        self.color = color
        self.font = font

    def draw(self, canvas: Canvas) -> int:
        font = self.font or (FONT_BIG if canvas.height >= 32 else FONT_TEXT)
        y = font.top_for(0, canvas.height)
        return canvas.draw_text(self.text, 0, y, self.color, font)
