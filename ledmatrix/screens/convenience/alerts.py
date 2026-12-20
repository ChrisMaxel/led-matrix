"""Severe weather alerts (National Weather Service) for your area.

Hidden when there are none. A new warning flashes across the whole panel once,
then shows as a red banner between every other screen until it expires:

    [!]  TORNADO WARNING           SEVERE THUNDERSTORM WARNING
    [!]  UNTIL 5:45 PM  COBB        UNTIL 6:15 PM  FULTON
"""

from __future__ import annotations

from ...alerts import Alert
from ...canvas import Canvas, Color
from ...drawn_logos import warning
from ...fonts import TWO_LINES
from ...logos import draw_logo
from ...sources import nws
from ..base import Screen

BANNER: Color = (150, 0, 0)
WHITE: Color = (255, 255, 255)
DETAIL: Color = (255, 210, 120)
PAD = 6
ICON = 24


def until_label(alert: nws.WeatherAlert) -> str:
    if not alert.ends:
        return ""
    t = alert.ends.astimezone()
    return f"UNTIL {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


class WeatherAlertScreen(Screen):
    refresh_interval = 120.0     # every 2 minutes
    interleave = True            # while there's a warning, show it between every screen

    def __init__(self, latitude: float, longitude: float, min_severity: str = "Severe"):
        """min_severity: Minor, Moderate, Severe or Extreme. Warnings (tornado, severe
        thunderstorm, flash flood...) are usually Severe or Extreme."""
        self.latitude = latitude
        self.longitude = longitude
        self.min_rank = nws.SEVERITY.index(min_severity) if min_severity in nws.SEVERITY else 3
        self.alerts: list[nws.WeatherAlert] = []
        self._seen: set[str] = set()

    def update_data(self) -> None:
        alerts = [a for a in nws.active_alerts(self.latitude, self.longitude) if a.rank >= self.min_rank]
        new = [a for a in alerts if a.id not in self._seen]
        if new:  # flash the most severe new one across the whole panel
            a = new[0]
            self.pending_alert = Alert(a.event.upper(), until_label(a), ((170, 0, 0), (60, 0, 0)), seconds=10.0)
        self._seen |= {a.id for a in alerts}
        self.alerts = alerts

    def draw(self, canvas: Canvas) -> int:
        if not self.alerts:
            return 0
        x = PAD
        for i, a in enumerate(self.alerts):
            if i:
                x += 16
            draw_logo(canvas, warning(ICON), x, (canvas.height - ICON) // 2)
            tx = x + ICON + 6
            area = a.area.split(";")[0].upper()
            detail = "  ".join(t for t in (until_label(a), area) if t)
            x = tx + max(canvas.draw_text(a.event.upper(), tx, TWO_LINES[0], WHITE),
                         canvas.draw_text(detail, tx, TWO_LINES[1], DETAIL))
        width = x + PAD
        # Red banner behind everything: fill the empty pixels only.
        for y in range(canvas.height):
            row = canvas.pixels[y]
            for px in range(width):
                if row[px] == (0, 0, 0):
                    row[px] = BANNER
        return width
