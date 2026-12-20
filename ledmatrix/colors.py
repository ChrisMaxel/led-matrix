"""Color helpers for LED-friendly output."""

from __future__ import annotations

from .canvas import Color


def hex_color(value: str | None, default: Color = (255, 255, 255)) -> Color:
    """'204e32' -> (32, 78, 50)."""
    if not value or len(value.lstrip("#")) != 6:
        return default
    v = value.lstrip("#")
    return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))


def vivid(color: Color, whiten: float = 0.2) -> Color:
    """Brighten a color for LEDs, keeping its hue.

    Dark brand colors (navy, forest green) are nearly invisible on a panel,
    so scale the brightest channel up to 255 and blend in a little white.
    """
    peak = max(color)
    if peak < 40:  # black or near-black: no usable hue
        return (255, 255, 255)
    r, g, b = (c * 255 / peak for c in color)
    return tuple(round(c + (255 - c) * whiten) for c in (r, g, b))  # type: ignore[return-value]


def is_grayish(color: Color) -> bool:
    return max(color) - min(color) < 40
