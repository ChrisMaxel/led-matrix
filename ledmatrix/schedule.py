"""When a screen should show: which days, and between which times.

In config.toml, on a [[screens]] entry. One time window:

    days = "weekdays"        # "daily", "weekdays", "weekends", or a list: ["mon", "wed", "fri"]
    start = "06:00"          # 24-hour time; leave both out for all day
    end = "09:30"            # an end before the start runs past midnight ("22:00" to "02:00")

Several times a day, on the same days:

    days = "weekdays"
    times = ["06:00-09:30", "16:00-18:30"]

Each time with its own days:

    times = [
        {days = "weekdays", start = "06:00", end = "09:30"},
        {days = ["sat"], start = "08:00", end = "12:00"},
    ]
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
ALL_DAYS = frozenset(range(7))
DAY_GROUPS = {
    "daily": set(ALL_DAYS), "everyday": set(ALL_DAYS), "all": set(ALL_DAYS), "": set(ALL_DAYS),
    "weekdays": {0, 1, 2, 3, 4}, "workdays": {0, 1, 2, 3, 4},
    "weekends": {5, 6}, "weekend": {5, 6},
}


def parse_days(value) -> set[int]:
    """'weekdays' / ['mon', 'tue'] / 'mon,wed' -> {0, 1, ...} (Monday = 0)."""
    if value is None:
        return set(ALL_DAYS)
    if isinstance(value, str):
        key = value.strip().lower()
        if key in DAY_GROUPS:
            return set(DAY_GROUPS[key])
        value = [v for v in key.replace(" ", ",").split(",") if v]
    days = set()
    for v in value:
        v = str(v).strip().lower()
        if v in DAY_GROUPS:                  # a group inside a list, e.g. ["weekends", "fri"]
            days |= DAY_GROUPS[v]
        elif v[:3] in DAY_NAMES:             # "mon", "Monday", ...
            days.add(DAY_NAMES.index(v[:3]))
    return days or set(ALL_DAYS)


def days_value(days: set[int]):
    """{0..4} -> "weekdays"; {0, 2} -> ["mon", "wed"]: how days are written in config.toml."""
    days = set(days)
    if days == set(ALL_DAYS):
        return "daily"
    for name in ("weekdays", "weekends"):
        if days == DAY_GROUPS[name]:
            return name
    return [DAY_NAMES[d] for d in sorted(days)]


def parse_time(value) -> time | None:
    """'6:30', '06:30', '18:00', '6:30 PM' -> time. Empty -> None. '24:00' = midnight."""
    if value in (None, ""):
        return None
    if isinstance(value, time):
        return value
    text = str(value).strip().upper().replace(".", "")
    pm, am = text.endswith("PM"), text.endswith("AM")
    text = text.removesuffix("PM").removesuffix("AM").strip()
    hour, _, minute = text.partition(":")
    h, m = int(hour), int(minute or 0)
    if pm and h < 12:
        h += 12
    if am and h == 12:
        h = 0
    return time(h % 24, m % 60)


def parse_range(text: str) -> tuple[time | None, time | None]:
    """'06:00-09:30' -> (06:00, 09:30). Either side may be empty: '18:00-' = until midnight."""
    start, _, end = str(text).replace("–", "-").partition("-")
    return parse_time(start.strip()), parse_time(end.strip())


@dataclass
class Window:
    """One stretch of time on some days, e.g. weekdays 06:00-09:30."""
    days: set[int] = field(default_factory=lambda: set(ALL_DAYS))
    start: time | None = None
    end: time | None = None

    @property
    def always(self) -> bool:
        return len(self.days) == 7 and self.start is None and self.end is None

    def active(self, now: datetime) -> bool:
        t, day = now.time(), now.weekday()
        start, end = self.start or time(0, 0), self.end
        if end is None or start == end:
            return day in self.days and t >= start
        if start < end:                      # e.g. 06:00-09:30
            return day in self.days and start <= t < end
        # Past midnight, e.g. 22:00-02:00: the early hours belong to the day before.
        if t >= start:
            return day in self.days
        return t < end and (day - 1) % 7 in self.days

    def describe_days(self) -> str:
        value = days_value(self.days)
        if isinstance(value, list):
            return ", ".join(d.title() for d in value)
        return {"daily": "every day"}.get(value, value)

    def describe_time(self) -> str:
        if self.start is None and self.end is None:
            return "all day"
        fmt = lambda t: t.strftime("%H:%M")
        return f"{fmt(self.start or time(0))}-{fmt(self.end) if self.end else '24:00'}"


@dataclass
class Schedule:
    windows: list[Window] = field(default_factory=lambda: [Window()])

    @classmethod
    def from_config(cls, entry: dict) -> "Schedule":
        days = entry.get("days")
        times = entry.get("times")
        if not times:
            return cls([Window(parse_days(days), parse_time(entry.get("start")), parse_time(entry.get("end")))])
        windows = []
        for t in times:
            if isinstance(t, dict):           # {days = ..., start = ..., end = ...}
                windows.append(Window(parse_days(t.get("days", days)),
                                      parse_time(t.get("start")), parse_time(t.get("end"))))
            else:                             # "06:00-09:30", on the entry's days
                windows.append(Window(parse_days(days), *parse_range(t)))
        return cls(windows)

    @property
    def always(self) -> bool:
        return any(w.always for w in self.windows)

    def active(self, now: datetime | None = None) -> bool:
        now = now or datetime.now()
        return any(w.active(now) for w in self.windows)

    def describe(self) -> str:
        if self.always:
            return "always"
        same_days = all(w.days == self.windows[0].days for w in self.windows)
        if same_days:
            return f"{self.windows[0].describe_days()} " + ", ".join(w.describe_time() for w in self.windows)
        return "; ".join(f"{w.describe_days()} {w.describe_time()}" for w in self.windows)


# -- the web page's view of a schedule ------------------------------------------------

def _clock(value) -> str:
    t = parse_time(value)
    return t.strftime("%H:%M") if t else ""


def entry_windows(entry: dict) -> list[dict]:
    """A [[screens]] entry's times as [{days, start, end}] for the web page; [] = always."""
    out = []
    for w in Schedule.from_config(entry).windows:
        if w.always:
            return []
        out.append({"days": days_value(w.days),
                    "start": _clock(w.start), "end": _clock(w.end) if w.end else ""})
    return out


def windows_config(windows: list[dict]) -> dict:
    """[{days, start, end}] from the web page -> the keys to write on the [[screens]] entry,
    in the simplest form that says it (see the top of this file). {} = always."""
    clean = []
    for w in windows:
        win = Window(parse_days(w.get("days")), parse_time(w.get("start")), parse_time(w.get("end")))
        if win.always:
            return {}
        clean.append(win)
    if not clean:
        return {}

    def days(win):
        return days_value(win.days)

    if len(clean) == 1:
        win = clean[0]
        out = {} if days(win) == "daily" else {"days": days(win)}
        if win.start:
            out["start"] = _clock(win.start)
        if win.end:
            out["end"] = _clock(win.end)
        return out
    if all(win.days == clean[0].days for win in clean):
        out = {} if days(clean[0]) == "daily" else {"days": days(clean[0])}
        out["times"] = [f"{_clock(win.start) or '00:00'}-{_clock(win.end) if win.end else '24:00'}"
                        for win in clean]
        return out
    times = []
    for win in clean:
        t = {"days": days(win)}
        if win.start:
            t["start"] = _clock(win.start)
        if win.end:
            t["end"] = _clock(win.end)
        times.append(t)
    return {"times": times}
