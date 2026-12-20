"""LED matrix display framework.

Content ("screens") draws into a Canvas; a Display backend shows that canvas
either in a terminal simulator or on real RGB LED matrix hardware.
"""

from .canvas import Canvas, Color
from .fonts import BitmapFont, FONT_5X7

__all__ = ["Canvas", "Color", "BitmapFont", "FONT_5X7"]
