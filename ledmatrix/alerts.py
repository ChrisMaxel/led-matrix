"""Full-panel alerts that interrupt the ticker for a few seconds, e.g. "TOUCHDOWN!"
or "TORNADO WARNING". The background flashes between two colors."""

from __future__ import annotations

from dataclasses import dataclass

from .canvas import Canvas, Color
from .fonts import FONT_5X7, FONT_BIG, FONT_TEXT, TWO_LINES
from .logos import Pixels, draw_logo

FLASH_EVERY = 0.4      # seconds per background color
SCROLL_SPEED = 45      # pixels/second when the text is wider than the panel


@dataclass
class Alert:
    title: str                                  # big, e.g. "TOUCHDOWN!"
    subtitle: str = ""                          # small, e.g. "PACKERS 21  BEARS 14"
    colors: tuple[Color, Color] = ((170, 0, 0), (40, 0, 0))   # flashing backgrounds
    text_color: Color = (255, 255, 255)
    seconds: float = 8.0
    logo: Pixels | None = None


def _text_left(alert: Alert) -> int:
    """Where the text area starts: after the logo, if there is one."""
    return len(alert.logo[0]) + 4 if alert.logo and alert.logo[0] else 0


def scrolls(alert: Alert, width: int) -> bool:
    """Whether the alert's text is too wide for the panel and scrolls across."""
    room = width - _text_left(alert)
    if FONT_BIG.text_width(alert.title) <= room:
        return False
    lines = [alert.title, alert.subtitle] if alert.subtitle else [alert.title]
    return max(FONT_TEXT.text_width(t) for t in lines) > room


def frame_key(alert: Alert, elapsed: float, width: int) -> tuple:
    """Frames of an alert that look the same get the same key, so each is drawn once."""
    phase = int(elapsed / FLASH_EVERY) % 2
    return (phase, round(elapsed * SCROLL_SPEED)) if scrolls(alert, width) else (phase,)


def draw_alert(canvas: Canvas, alert: Alert, elapsed: float) -> None:
    """Draw one frame of an alert, `elapsed` seconds after it started."""
    canvas.clear(alert.colors[int(elapsed / FLASH_EVERY) % 2])
    if alert.logo:
        draw_logo(canvas, alert.logo, 1, 1)
    x0 = _text_left(alert)
    room = canvas.width - x0

    # Big title with a small subtitle under it, or two normal lines if it won't fit.
    big_w = FONT_BIG.text_width(alert.title)
    if big_w <= room:
        title_w = big_w
        sub_w = FONT_5X7.text_width(alert.subtitle)
        width = max(title_w, sub_w)
        x = x0 + max(0, (room - width) // 2)
        canvas.draw_text(alert.title, x + (width - title_w) // 2, FONT_BIG.top_for(1, FONT_BIG.cap_height),
                         alert.text_color, FONT_BIG)
        if alert.subtitle:
            canvas.draw_text(alert.subtitle, x + (width - sub_w) // 2, 24, alert.text_color, FONT_5X7)
        return

    lines = [alert.title, alert.subtitle] if alert.subtitle else [alert.title]
    width = max(FONT_TEXT.text_width(t) for t in lines)
    if width <= room:
        x = x0 + (room - width) // 2
    else:  # too wide: scroll it across, wrapping around
        span = width + 40
        x = x0 + room - round(elapsed * SCROLL_SPEED) % (span + room)
    ys = TWO_LINES if len(lines) == 2 else (FONT_TEXT.top_for(0, canvas.height),)
    for text, y in zip(lines, ys):
        canvas.draw_text(text, x + (width - FONT_TEXT.text_width(text)) // 2, y, alert.text_color)
