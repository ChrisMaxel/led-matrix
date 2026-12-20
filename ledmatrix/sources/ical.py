"""Calendar events from iCal (.ics) feeds, e.g. Google Calendar's private address.

Google Calendar: Settings > (your calendar) > Integrate calendar >
"Secret address in iCal format". No Google account login or API project needed.

Needs: pip install icalendar recurring-ical-events  (expands repeating events)
"""

from __future__ import annotations

import importlib.util
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path


@dataclass
class Event:
    title: str
    start: datetime          # local time
    end: datetime
    all_day: bool
    calendar: str            # which calendar it came from (config name)


def available() -> bool:
    return all(importlib.util.find_spec(m) for m in ("icalendar", "recurring_ical_events"))


def _read(url: str) -> bytes:
    """An https:// address, or a local .ics file (handy for testing)."""
    if not url.startswith(("http://", "https://", "webcal://")):
        return Path(url).read_bytes()
    url = url.replace("webcal://", "https://", 1)
    req = urllib.request.Request(url, headers={"User-Agent": "ledmatrix ticker"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


class NotAnICalFeed(ValueError):
    """The address returned a web page instead of calendar data."""


def _calendar_data(url: str) -> bytes:
    data = _read(url)
    if not data.lstrip().startswith(b"BEGIN:VCALENDAR"):
        # e.g. a calendar.google.com/calendar/u/0?cid=... link, which opens the
        # calendar in a browser instead of downloading it.
        raise NotAnICalFeed("use the calendar's 'Secret address in iCal format' (ends in .ics)")
    return data


def _local(value: date | datetime) -> tuple[datetime, bool]:
    """iCal start/end -> (local datetime, is all-day)."""
    if not isinstance(value, datetime):              # all-day: a plain date
        return datetime.combine(value, time()).astimezone(), True
    if value.tzinfo is None:                         # "floating" time: already local
        return value.astimezone(), False
    return value.astimezone(), False


def events(url: str, name: str, days: int = 7) -> list[Event]:
    """Events from now through the next `days` days, repeating ones expanded."""
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(_calendar_data(url))
    now = datetime.now().astimezone()
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    for comp in recurring_ical_events.of(cal).between(start_day, start_day + timedelta(days=days)):
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            continue
        start, all_day = _local(comp.decoded("DTSTART"))
        end_raw = comp.get("DTEND")
        if end_raw is not None:
            end, _ = _local(comp.decoded("DTEND"))
        else:
            end = start + (timedelta(days=1) if all_day else timedelta(hours=1))
        if end <= now:
            continue  # already over
        out.append(Event(str(comp.get("SUMMARY", "(no title)")), start, end, all_day, name))
    return out
