"""This week's calendar events, grouped by day. Calendars are set in config.toml.

    TODAY    [THANKSGIVING]  TENNIS   |  TOMORROW  DINNER AT MOM'S  |  SUN     HAIRCUT       10 AM
    NOV 26   [BLACK FRIDAY]  6 PM     |  NOV 27    2:30 PM          |  NOV 29  PACKERS GAME  1 PM
             DENTIST 9 AM             |                             |

All-day events are filled chips (like Google Calendar) listed first; timed events
show their title, then their time (under it when there's room). Each calendar has
its own color. A day with more than three events continues in another column.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ...canvas import Canvas, Color
from ...colors import hex_color
from ...drawn_logos import calendar as calendar_icon
from ...logos import draw_logo
from ...fonts import CENTER_Y, FONT_MEDIUM, THREE_LINES, plain
from ...sources import ical
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
TODAY: Color = (255, 200, 0)
DIVIDER: Color = (55, 55, 65)

FONT = FONT_MEDIUM
LINE_Y = THREE_LINES
ROWS = len(LINE_Y)   # events per column
LABEL_GAP = 10       # between the day label and its events
COLUMN_GAP = 14      # between columns of events in the same day
TIME_GAP = 6         # between an event's title and its time
CHIP_PAD = 3         # inside an all-day chip, left and right
CHIP_DIM = 0.4       # chip background = calendar color at this brightness
DAY_GAP = 9          # each side of the line between days
MAX_TITLE = 30       # characters


def day_name(day: date, today: date) -> str:
    if day == today:
        return "TODAY"
    if day == today + timedelta(days=1):
        return "TOMORROW"
    return f"{day:%a}".upper()


def short_title(title: str) -> str:
    title = plain(title).upper()
    return title if len(title) <= MAX_TITLE else title[:MAX_TITLE - 3].rstrip() + "..."


def time_label(t: datetime) -> str:
    hour = t.hour % 12 or 12
    suffix = "AM" if t.hour < 12 else "PM"
    return f"{hour} {suffix}" if t.minute == 0 else f"{hour}:{t:%M} {suffix}"


class CalendarScreen(Screen):
    refresh_interval = 900.0    # every 15 minutes

    def __init__(self, calendars: list[dict], days: int = 7, max_events: int = 20):
        """calendars: [{"name": ..., "url": ..., "color": "hex"}] from config.toml."""
        self.calendars = [c for c in calendars if c.get("url")]
        self.colors = {c.get("name", ""): hex_color(c.get("color"), WHITE) for c in self.calendars}
        self.days = days
        self.max_events = max_events
        self.events: list[ical.Event] | None = None

    def update_data(self) -> None:
        if not self.calendars or not ical.available():
            return
        found = []
        for c in self.calendars:
            found += ical.events(c["url"], c.get("name", ""), self.days)
        found.sort(key=lambda e: (e.start.date(), not e.all_day, e.start))
        self.events = found[:self.max_events]

    # -- drawing -----------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if not self.calendars:
            return canvas.draw_text("CALENDAR: ADD ONE IN CONFIG.TOML", 0, CENTER_Y, LABEL)
        if not ical.available():
            return canvas.draw_text("CALENDAR: PIP INSTALL ICALENDAR RECURRING-ICAL-EVENTS",
                                    0, CENTER_Y, LABEL)
        if self.events is None:
            if isinstance(self.last_error, ical.NotAnICalFeed):
                return canvas.draw_text("CALENDAR: USE THE SECRET ICAL ADDRESS (.ICS) - SEE README",
                                        0, CENTER_Y, LABEL)
            return self.draw_status(canvas, "CALENDAR")
        if not self.events:
            return 0  # nothing this week: hide

        today = datetime.now().date()
        x = draw_logo(canvas, calendar_icon(today), 0, 1)   # today's date on a calendar page
        days: dict[date, list[ical.Event]] = {}
        for e in self.events:
            days.setdefault(max(e.start.date(), today), []).append(e)  # ongoing = today

        for day, events in days.items():
            x = self._divider(canvas, x)
            x = self._draw_day(canvas, day, events, today, x)
        return x

    def _draw_day(self, canvas: Canvas, day: date, events: list[ical.Event], today: date, left: int) -> int:
        """Day name over date, then the events listed down the rows, all-day first."""
        x = left + max(
            canvas.draw_text(day_name(day, today), left, LINE_Y[0], TODAY if day == today else WHITE, FONT),
            canvas.draw_text(f"{day:%b} {day.day}".upper(), left, LINE_Y[1], LABEL, FONT),
        ) + LABEL_GAP

        events = sorted(events, key=lambda e: (not e.all_day, e.start))
        for i in range(0, len(events), ROWS):
            if i:
                x += COLUMN_GAP
            x += self._draw_column(canvas, events[i:i + ROWS], x)
        return x

    def _draw_column(self, canvas: Canvas, events: list[ical.Event], x: int) -> int:
        """Up to three events, one per row: title, then time. The times line up in
        their own column after the longest title, like a table.

        When there's room (e.g. a day with one timed event), each timed event takes
        two rows instead, title over time, which is narrower.
        """
        timed = sum(1 for e in events if not e.all_day)
        if len(events) + timed <= ROWS:
            return self._draw_stacked(canvas, events, x)
        titles = {id(e): short_title(e.title) for e in events}
        title_w = max((FONT.text_width(titles[id(e)]) for e in events if not e.all_day), default=0)
        time_x = x + title_w + TIME_GAP
        widths = []
        for row, e in enumerate(events):
            color = self.colors.get(e.calendar, WHITE)
            if e.all_day:
                widths.append(self._draw_chip(canvas, titles[id(e)], color, x, row))
                continue
            canvas.draw_text(titles[id(e)], x, LINE_Y[row], color, FONT)
            widths.append(time_x - x + canvas.draw_text(time_label(e.start), time_x, LINE_Y[row], LABEL, FONT))
        return max(widths)

    def _draw_stacked(self, canvas: Canvas, events: list[ical.Event], x: int) -> int:
        """All-day chips one row each; timed events as title over time."""
        row, widths = 0, []
        for e in events:
            color = self.colors.get(e.calendar, WHITE)
            if e.all_day:
                widths.append(self._draw_chip(canvas, short_title(e.title), color, x, row))
                row += 1
            else:
                widths.append(max(
                    canvas.draw_text(short_title(e.title), x, LINE_Y[row], color, FONT),
                    canvas.draw_text(time_label(e.start), x, LINE_Y[row + 1], LABEL, FONT)))
                row += 2
        return max(widths)

    @staticmethod
    def _draw_chip(canvas: Canvas, title: str, color: Color, x: int, row: int) -> int:
        """An all-day event: white text on a block of its calendar's color."""
        w = FONT.text_width(title) + 2 * CHIP_PAD
        top = LINE_Y[row] + FONT.cap_top - 1
        fill = tuple(round(c * CHIP_DIM) for c in color)
        canvas.fill_rect(x, top, w, FONT.cap_height + 1, fill)  # type: ignore[arg-type]
        canvas.draw_text(title, x + CHIP_PAD, LINE_Y[row], WHITE, FONT)
        return w

    @staticmethod
    def _divider(canvas: Canvas, x: int) -> int:
        x += DAY_GAP
        for y in range(2, canvas.height - 2):
            canvas.set_pixel(x, y, DIVIDER)
        return x + 1 + DAY_GAP
