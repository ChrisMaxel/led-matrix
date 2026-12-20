"""The project's logo: a little microchip whose die is a 4x4 grid of RGB LEDs.

On the start-up screen it powers up: the pins light one by one around the chip, then
the LEDs switch on in a diagonal wave and keep slowly cycling through the rainbow.
The web page uses a still copy as its icon (png()).

     ▪ ▪ ▪ ▪
   ▪┌───────┐▪
    │ ● ● ● ●│
   ▪│ ● ● ● ●│▪
    │ ● ● ● ●│
   ▪│ ● ● ● ●│▪
    └───────┘
     ▪ ▪ ▪ ▪
"""

from __future__ import annotations

import colorsys

from .canvas import Canvas, Color

SIZE = 24                      # the logo is SIZE x SIZE pixels
BODY = (3, 3, 18, 18)          # x, y, width, height of the chip's body
PIN_LEN = 2
PIN_SPOTS = (7, 10, 13, 16)    # where the pins sit along each side (1 pixel wide each)
LEDS, LED_SIZE, LED_GAP = 4, 3, 1
DIE = (BODY[0] + 2, BODY[1] + 2)   # top-left of the LED grid

BODY_COLOR: Color = (22, 24, 36)
RIM_COLOR: Color = (78, 86, 120)
PIN_OFF: Color = (40, 42, 52)
PIN_ON: Color = (215, 180, 90)      # gold contacts
DOT_COLOR: Color = (200, 200, 215)  # the pin-1 marker
LED_OFF: Color = (34, 36, 50)


def _flip(x: int, w: int, mirror: bool) -> int:
    return SIZE - x - w if mirror else x


def pins(mirror: bool = False) -> list[tuple[int, int, int, int]]:
    """Each pin as (x, y, w, h), in order clockwise from the top-left one (counter-
    clockwise from the top-right one when mirrored, for a chip on the right)."""
    bx, by, bw, bh = BODY
    out = [(x, by - PIN_LEN, 1, PIN_LEN) for x in PIN_SPOTS]                        # top, left to right
    out += [(bx + bw, y, PIN_LEN, 1) for y in PIN_SPOTS]                            # right, top to bottom
    out += [(x, by + bh, 1, PIN_LEN) for x in reversed(PIN_SPOTS)]                  # bottom, right to left
    out += [(bx - PIN_LEN, y, PIN_LEN, 1) for y in reversed(PIN_SPOTS)]             # left, bottom to top
    return [(_flip(x, w, mirror), y, w, h) for x, y, w, h in out]


def leds(mirror: bool = False) -> list[tuple[int, int, int, int]]:
    """Each LED as (x, y, row, column). Mirrored, column 0 is on the right, so two
    chips facing each other light up and color the same way."""
    step = LED_SIZE + LED_GAP
    return [(_flip(DIE[0] + c * step, LED_SIZE, mirror), DIE[1] + r * step, r, c)
            for r in range(LEDS) for c in range(LEDS)]


def led_color(row: int, col: int, t: float) -> Color:
    """The rainbow drifting diagonally across the die."""
    hue = (0.55 + (row + col) * 0.07 + t * 0.12) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.85, 1.0)
    return (round(r * 255), round(g * 255), round(b * 255))


def draw_body(canvas: Canvas, x: int, y: int, mirror: bool = False) -> None:
    """The chip without its pins or LEDs lit."""
    bx, by, bw, bh = BODY
    canvas.fill_rect(x + bx, y + by, bw, bh, RIM_COLOR)
    canvas.fill_rect(x + bx + 1, y + by + 1, bw - 2, bh - 2, BODY_COLOR)
    for cx, cy in ((bx, by), (bx + bw - 1, by), (bx, by + bh - 1), (bx + bw - 1, by + bh - 1)):
        canvas.set_pixel(x + cx, y + cy, (0, 0, 0))                         # rounded corners
    canvas.set_pixel(x + _flip(bx + 1, 1, mirror), y + by + bh - 2, DOT_COLOR)   # pin-1 marker
    for px, py, pw, ph in pins(mirror):
        canvas.fill_rect(x + px, y + py, pw, ph, PIN_OFF)
    for lx, ly, _, _ in leds(mirror):
        canvas.fill_rect(x + lx, y + ly, LED_SIZE, LED_SIZE, LED_OFF)


def draw(canvas: Canvas, x: int, y: int, t: float = 0.0, mirror: bool = False) -> int:
    """The whole logo, powered up, with its rainbow at time t. Returns its width."""
    draw_body(canvas, x, y, mirror)
    for px, py, pw, ph in pins(mirror):
        canvas.fill_rect(x + px, y + py, pw, ph, PIN_ON)
    for lx, ly, r, c in leds(mirror):
        canvas.fill_rect(x + lx, y + ly, LED_SIZE, LED_SIZE, led_color(r, c, t))
    return SIZE


def png(scale: int = 8, t: float = 0.0) -> bytes | None:
    """The logo as crisp pixel art (transparent around it), for the web page's icon.
    None without Pillow."""
    try:
        from PIL import Image
    except ImportError:
        return None
    import io

    canvas = Canvas(SIZE, SIZE)
    draw(canvas, 0, 0, t)
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    for yy, row in enumerate(canvas.pixels):
        for xx, color in enumerate(row):
            if color != (0, 0, 0):
                img.putpixel((xx, yy), color + (255,))
    out = io.BytesIO()
    img.resize((SIZE * scale, SIZE * scale), Image.NEAREST).save(out, "PNG", optimize=True)
    return out.getvalue()
