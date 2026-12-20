"""In-memory pixel buffers: Canvas, which screens draw into, and Frame, a finished
picture kept as raw RGB bytes so it can be copied around quickly."""

from __future__ import annotations

from itertools import chain
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .fonts import BitmapFont

Color = tuple[int, int, int]
BLACK: Color = (0, 0, 0)


class Canvas:
    """A width x height grid of RGB pixels. (0, 0) is the top-left corner."""

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.pixels: list[list[Color]] = [[BLACK] * width for _ in range(height)]

    def clear(self, color: Color = BLACK) -> None:
        for row in self.pixels:
            row[:] = [color] * self.width

    def set_pixel(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y][x] = color

    def get_pixel(self, x: int, y: int) -> Color:
        return self.pixels[y][x]

    def fill_rect(self, x: int, y: int, w: int, h: int, color: Color) -> None:
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, self.width), min(y + h, self.height)
        for yy in range(y0, y1):
            row = self.pixels[yy]
            for xx in range(x0, x1):
                row[xx] = color

    def blit(self, src: "Canvas", dx: int, dy: int = 0, src_width: int | None = None) -> None:
        """Copy the first src_width columns of src onto this canvas at (dx, dy)."""
        w = src.width if src_width is None else min(src_width, src.width)
        x0, x1 = max(0, -dx), min(w, self.width - dx)
        if x0 >= x1:
            return
        for y in range(src.height):
            ty = y + dy
            if 0 <= ty < self.height:
                self.pixels[ty][dx + x0 : dx + x1] = src.pixels[y][x0:x1]

    def to_frame(self, width: int | None = None) -> "Frame":
        """The first `width` columns as a Frame (raw RGB bytes)."""
        w = self.width if width is None else max(0, min(width, self.width))
        return Frame(w, self.height, b"".join(bytes(chain.from_iterable(row[:w])) for row in self.pixels))

    def draw_text(
        self,
        text: str,
        x: int,
        y: int,
        color: Color,
        font: "BitmapFont | None" = None,
        scale: int = 1,
        spacing: int | None = None,   # None = the font's own spacing
    ) -> int:
        """Draw text with its top-left at (x, y). Returns the width in pixels.

        Pixels that fall outside the canvas are clipped, so x may be negative
        (useful for scrolling text off the left edge).
        """
        if font is None:
            from .fonts import FONT_TEXT

            font = FONT_TEXT

        if spacing is None:
            spacing = font.spacing
        cursor = x
        for ch in text:
            columns = font.glyph(ch)
            glyph_w = len(columns) * scale
            # Skip glyphs that are entirely off-screen.
            if cursor + glyph_w >= 0 and cursor < self.width:
                for col_index, bits in enumerate(columns):
                    px = cursor + col_index * scale
                    row = 0
                    while bits:
                        if bits & 1:
                            if scale == 1:
                                self.set_pixel(px, y + row, color)
                            else:
                                self.fill_rect(px, y + row * scale, scale, scale, color)
                        bits >>= 1
                        row += 1
            cursor += glyph_w + spacing * scale
        return font.text_width(text, scale, spacing)


class Frame:
    """A finished picture as raw RGB bytes, row after row (3 bytes per pixel).

    Drawing pixel by pixel in Python is slow on a Raspberry Pi, so screens draw into
    a Canvas only when their content changes; scrolling then just copies byte ranges
    between Frames, which is fast.
    """

    def __init__(self, width: int, height: int, rgb: bytes | bytearray | None = None):
        self.width = width
        self.height = height
        self.rgb = bytearray(rgb) if rgb is not None else bytearray(width * height * 3)
        if len(self.rgb) != width * height * 3:
            raise ValueError("rgb must hold width * height * 3 bytes")

    def clear(self) -> None:
        self.rgb[:] = bytes(len(self.rgb))

    def paste(self, src: "Frame", dx: int, dy: int = 0) -> None:
        """Copy src onto this frame with its top-left corner at (dx, dy), clipped."""
        x0, x1 = max(0, -dx), min(src.width, self.width - dx)
        if x0 >= x1:
            return
        stride, src_stride = self.width * 3, src.width * 3
        n = (x1 - x0) * 3
        for y in range(max(0, -dy), min(src.height, self.height - dy)):
            to = (y + dy) * stride + (dx + x0) * 3
            frm = y * src_stride + x0 * 3
            self.rgb[to : to + n] = src.rgb[frm : frm + n]

    def copy_from(self, src: "Frame") -> None:
        """Make this frame the same picture as src (same size)."""
        self.rgb[:] = src.rgb

    @property
    def pixels(self) -> list[list[Color]]:
        """Rows of (r, g, b) tuples (for the terminal simulator)."""
        rgb, stride = self.rgb, self.width * 3
        return [[tuple(rgb[i : i + 3]) for i in range(y * stride, (y + 1) * stride, 3)]
                for y in range(self.height)]
