"""World clocks: the time in the cities you pick, with a sun or moon for day or night
there and the day if it's not the same as here.

    ☀ NEW YORK   |  ☾ LONDON    |  ☾ TOKYO
      3:42 PM    |    8:42 PM   |    5:42 AM
      HERE       |    +5 HRS    |    TOMORROW
"""

from __future__ import annotations

from datetime import datetime

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, FONT_TEXT, THREE_LINES
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
NAME: Color = (120, 200, 255)
SUN: Color = (255, 210, 60)
MOON: Color = (200, 210, 255)
DIVIDER: Color = (55, 55, 65)

# Common time zones for the web page: (zone, label).
ZONES = [
    ("local", "This device's time zone"),
    ("Pacific/Honolulu", "Honolulu"), ("America/Anchorage", "Anchorage"),
    ("America/Los_Angeles", "Los Angeles (Pacific)"), ("America/Phoenix", "Phoenix (Arizona)"),
    ("America/Denver", "Denver (Mountain)"), ("America/Chicago", "Chicago (Central)"),
    ("America/New_York", "New York (Eastern)"), ("America/Halifax", "Halifax (Atlantic)"),
    ("America/Mexico_City", "Mexico City"), ("America/Bogota", "Bogota"), ("America/Sao_Paulo", "Sao Paulo"),
    ("America/Argentina/Buenos_Aires", "Buenos Aires"), ("Atlantic/Reykjavik", "Reykjavik"),
    ("Europe/London", "London"), ("Europe/Dublin", "Dublin"), ("Europe/Lisbon", "Lisbon"),
    ("Europe/Paris", "Paris"), ("Europe/Berlin", "Berlin"), ("Europe/Madrid", "Madrid"), ("Europe/Rome", "Rome"),
    ("Europe/Amsterdam", "Amsterdam"), ("Europe/Stockholm", "Stockholm"), ("Europe/Warsaw", "Warsaw"),
    ("Europe/Athens", "Athens"), ("Europe/Istanbul", "Istanbul"), ("Europe/Moscow", "Moscow"),
    ("Africa/Cairo", "Cairo"), ("Africa/Johannesburg", "Johannesburg"), ("Africa/Lagos", "Lagos"),
    ("Africa/Nairobi", "Nairobi"), ("Asia/Dubai", "Dubai"), ("Asia/Karachi", "Karachi"),
    ("Asia/Kolkata", "India"), ("Asia/Bangkok", "Bangkok"), ("Asia/Singapore", "Singapore"),
    ("Asia/Hong_Kong", "Hong Kong"), ("Asia/Shanghai", "Shanghai"), ("Asia/Manila", "Manila"),
    ("Asia/Seoul", "Seoul"), ("Asia/Tokyo", "Tokyo"), ("Australia/Perth", "Perth"),
    ("Australia/Brisbane", "Brisbane"), ("Australia/Sydney", "Sydney"), ("Pacific/Auckland", "Auckland"),
    ("UTC", "UTC"),
]

SUN_ART = ["..#..", "#.#.#", ".###.", "##### ", ".###.", "#.#.#", "..#.."]
MOON_ART = [".##..", "##...", "#....", "#....", "#....", "##...", ".##.."]


def _zone(name: str):
    if not name or name == "local":
        return None
    from zoneinfo import ZoneInfo

    return ZoneInfo(name)


class ClocksScreen(Screen):
    redraw_every = 1.0

    def __init__(self, clocks: list[dict], hour24: bool = False):
        self.clocks = []
        self.errors = []
        for c in clocks:
            try:
                self.clocks.append((str(c.get("name") or c.get("zone") or "HERE"), _zone(c.get("zone", "local"))))
            except Exception as exc:          # an unknown zone name: say which
                self.errors.append(f"{c.get('zone')}: {exc}")
        if not self.clocks:
            self.clocks = [("HERE", None)]
        self.hour24 = hour24

    def draw(self, canvas: Canvas) -> int:
        here = datetime.now().astimezone()
        x = 0
        for n, (name, zone) in enumerate(self.clocks):
            if n:
                x += 9
                for y in range(2, canvas.height - 2):
                    canvas.set_pixel(x, y, DIVIDER)
                x += 10
            x = self._clock(canvas, x, name, zone, here)
        return x

    def _clock(self, canvas: Canvas, left: int, name: str, zone, here: datetime) -> int:
        t = here.astimezone(zone) if zone else here
        day = 6 <= t.hour < 18
        art, color = (SUN_ART, SUN) if day else (MOON_ART, MOON)
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch == "#":
                    canvas.set_pixel(left + dx, THREE_LINES[0] + FONT_MEDIUM.cap_top + 1 + dy, color)
        x = left + 8
        w1 = canvas.draw_text(name.upper(), x, THREE_LINES[0], NAME, FONT_MEDIUM)
        if self.hour24:
            clock = f"{t:%H:%M}"
        else:
            clock = f"{t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"
        w2 = canvas.draw_text(clock, x, THREE_LINES[1], WHITE, FONT_MEDIUM)
        days = (t.date() - here.date()).days
        if days:
            note = "TOMORROW" if days == 1 else ("YESTERDAY" if days == -1 else f"{t:%a}".upper())
        else:
            diff = (t.utcoffset() - here.utcoffset()).total_seconds() / 3600 if zone else 0
            note = "SAME TIME" if not diff else f"{diff:+g} HRS"
            if not zone:
                note = f"{t:%a}".upper()
        w3 = canvas.draw_text(note, x, THREE_LINES[2], LABEL, FONT_MEDIUM)
        return x + max(w1, w2, w3)
