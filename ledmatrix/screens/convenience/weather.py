"""Current conditions + forecast in 3-hour steps, from Open-Meteo (free, no API key).

Each city in config.toml ([[weather.cities]]) gets its own screen.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, THREE_LINES
from ...weather_icons import draw_weather_icon
from ..base import Screen

API_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

SLOT_HOURS = 3      # forecast step
SLOT_COUNT = 3      # how many forecast blocks to show
SLOT_GAP = 12       # space between forecast blocks
COL_GAP = 9         # space between columns
DIVIDER_GAP = 9     # space either side of the line between "now" and the forecast

# Three lines of text; icons sit under the first line, filling the other two.
FONT = FONT_MEDIUM
LINE_Y = THREE_LINES
ICON_W, ICON_H, ICON_Y = 24, 21, 11     # rows 11-31

# A deliberately small palette: white for values, one gray for labels, color for meaning.
WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
RAIN: Color = (80, 160, 255)
SNOW: Color = (190, 230, 255)
HIGH: Color = (255, 150, 70)
LOW: Color = (110, 170, 255)
DIVIDER: Color = (55, 55, 65)
DAY_HOUR: Color = (255, 170, 40)      # forecast times while the sun is up...
NIGHT_HOUR: Color = (150, 130, 255)   # ...and after dark
SNOW_CODES = {71, 73, 75, 77, 85, 86}

# WMO weather code -> (icon kind, day label, night label)
WMO_CODES: dict[int, tuple[str, str, str]] = {
    0: ("clear", "SUNNY", "CLEAR"),
    1: ("clear", "MOSTLY SUNNY", "MOSTLY CLEAR"),
    2: ("partly_cloudy", "PARTLY CLOUDY", "PARTLY CLOUDY"),
    3: ("cloudy", "CLOUDY", "CLOUDY"),
    45: ("fog", "FOG", "FOG"),
    48: ("fog", "FOG", "FOG"),
    51: ("drizzle", "DRIZZLE", "DRIZZLE"),
    53: ("drizzle", "DRIZZLE", "DRIZZLE"),
    55: ("drizzle", "DRIZZLE", "DRIZZLE"),
    56: ("drizzle", "FRZ DRIZZLE", "FRZ DRIZZLE"),
    57: ("drizzle", "FRZ DRIZZLE", "FRZ DRIZZLE"),
    61: ("rain", "LIGHT RAIN", "LIGHT RAIN"),
    63: ("rain", "RAIN", "RAIN"),
    65: ("rain", "HEAVY RAIN", "HEAVY RAIN"),
    66: ("rain", "FREEZING RAIN", "FREEZING RAIN"),
    67: ("rain", "FREEZING RAIN", "FREEZING RAIN"),
    71: ("snow", "LIGHT SNOW", "LIGHT SNOW"),
    73: ("snow", "SNOW", "SNOW"),
    75: ("snow", "HEAVY SNOW", "HEAVY SNOW"),
    77: ("snow", "SNOW", "SNOW"),
    80: ("rain", "SHOWERS", "SHOWERS"),
    81: ("rain", "SHOWERS", "SHOWERS"),
    82: ("rain", "HEAVY SHOWERS", "HEAVY SHOWERS"),
    85: ("snow", "SNOW SHOWERS", "SNOW SHOWERS"),
    86: ("snow", "SNOW SHOWERS", "SNOW SHOWERS"),
    95: ("thunderstorm", "T-STORMS", "T-STORMS"),
    96: ("thunderstorm", "T-STORMS", "T-STORMS"),
    99: ("thunderstorm", "T-STORMS", "T-STORMS"),
}


def describe(code: int, is_day: bool) -> tuple[str, str]:
    """Return (icon name, label) for a WMO weather code."""
    kind, day_label, night_label = WMO_CODES.get(code, ("cloudy", "?", "?"))
    if kind in ("clear", "partly_cloudy"):
        kind += "_day" if is_day else "_night"
    return kind, day_label if is_day else night_label


def temp_color(f: float) -> Color:
    """Blue when cold, white when mild, orange/red when hot."""
    stops = [(20, (120, 160, 255)), (45, (150, 220, 255)), (65, (255, 255, 255)),
             (80, (255, 200, 80)), (95, (255, 90, 60))]
    if f <= stops[0][0]:
        return stops[0][1]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if f <= t1:
            k = (f - t0) / (t1 - t0)
            return tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))  # type: ignore[return-value]
    return stops[-1][1]


def hour_label(h: int) -> str:
    """15 -> '3P', 0 -> '12A'."""
    return f"{h % 12 or 12}{'A' if h < 12 else 'P'}"


def uv_color(uv: float) -> Color:
    """EPA UV scale: low, moderate, high, very high, extreme."""
    for limit, color in ((3, (60, 220, 90)), (6, (255, 210, 0)), (8, (255, 140, 0)), (11, (255, 70, 70))):
        if uv < limit:
            return color
    return (200, 100, 255)


def aqi_color(aqi: int) -> Color:
    """US AQI: good, moderate, unhealthy for sensitive groups, unhealthy, very unhealthy, hazardous."""
    for limit, color in ((51, (60, 220, 90)), (101, (255, 210, 0)), (151, (255, 140, 0)),
                         (201, (255, 70, 70)), (301, (180, 90, 255))):
        if aqi < limit:
            return color
    return (200, 40, 80)


@dataclass
class Hour:
    temp: float
    rain: int       # chance of rain or snow, %
    code: int
    is_day: bool
    uv: float


@dataclass
class WeatherData:
    temp: float
    feels_like: float
    code: int
    is_day: bool
    uv: float
    aqi: int | None
    high: float
    low: float
    hours: dict[datetime, Hour]  # keyed by local time (naive)
    utc_offset: timedelta

    def local_now(self) -> datetime:
        return (datetime.now(timezone.utc) + self.utc_offset).replace(tzinfo=None)


class WeatherScreen(Screen):
    refresh_interval = 600.0  # seconds between API calls

    def __init__(self, latitude: float, longitude: float, name: str = "", forecast: bool = True):
        """name: the city, shown over the current conditions (e.g. "Naples").
        forecast: False shows just the current conditions (handy for extra cities)."""
        self.latitude = latitude
        self.longitude = longitude
        self.name = name
        self.forecast = forecast
        self.data: WeatherData | None = None

    # -- data --------------------------------------------------------------

    def update_data(self) -> None:
        query = urllib.parse.urlencode({
            "latitude": self.latitude,
            "longitude": self.longitude,
            "current": "temperature_2m,apparent_temperature,weather_code,is_day,uv_index",
            "hourly": "temperature_2m,precipitation_probability,weather_code,is_day,uv_index",
            "daily": "temperature_2m_max,temperature_2m_min",
            "temperature_unit": "fahrenheit",
            "timezone": "auto",
            "forecast_days": 2,
        })
        with urllib.request.urlopen(f"{API_URL}?{query}", timeout=15) as resp:
            raw = json.load(resp)

        h = raw["hourly"]
        hours = {
            datetime.fromisoformat(t): Hour(temp, rain or 0, code, bool(day), uv or 0.0)
            for t, temp, rain, code, day, uv in zip(
                h["time"], h["temperature_2m"], h["precipitation_probability"],
                h["weather_code"], h["is_day"], h["uv_index"])
        }
        cur = raw["current"]
        self.data = WeatherData(  # single assignment = safe to swap from another thread
            temp=cur["temperature_2m"],
            feels_like=cur["apparent_temperature"],
            code=cur["weather_code"],
            is_day=bool(cur["is_day"]),
            uv=cur.get("uv_index") or 0.0,
            aqi=self._air_quality(),
            high=raw["daily"]["temperature_2m_max"][0],
            low=raw["daily"]["temperature_2m_min"][0],
            hours=hours,
            utc_offset=timedelta(seconds=raw["utc_offset_seconds"]),
        )

    def _air_quality(self) -> int | None:
        """Current US AQI (Open-Meteo air quality). Optional: None if unavailable."""
        query = urllib.parse.urlencode({"latitude": self.latitude, "longitude": self.longitude,
                                        "current": "us_aqi", "timezone": "auto"})
        try:
            with urllib.request.urlopen(f"{AIR_URL}?{query}", timeout=15) as resp:
                aqi = json.load(resp)["current"]["us_aqi"]
            return None if aqi is None else round(aqi)
        except Exception:
            return None

    def forecast_slots(self, data: WeatherData, count: int) -> list[tuple[datetime, Hour]]:
        """Next `count` 3-hour blocks starting at the next 12/3/6/9 o'clock.

        Each block shows the temperature at its start, and the highest chance of
        rain, the most severe weather and the strongest UV within the block.
        """
        now = data.local_now().replace(minute=0, second=0, microsecond=0)
        start = now + timedelta(hours=SLOT_HOURS - now.hour % SLOT_HOURS)
        slots = []
        for i in range(count):
            t = start + timedelta(hours=i * SLOT_HOURS)
            block = [data.hours[t + timedelta(hours=k)]
                     for k in range(SLOT_HOURS) if t + timedelta(hours=k) in data.hours]
            if not block:
                break
            slots.append((t, Hour(
                temp=block[0].temp,
                rain=max(b.rain for b in block),
                code=max(b.code for b in block),  # higher WMO code = more severe
                is_day=block[0].is_day,
                uv=max(b.uv for b in block),
            )))
        return slots

    # -- drawing -----------------------------------------------------------
    #
    #  NAPLES       45° FL 38° |  HI 53°  |    9P     46°      12A     46°
    #  [  icon  ]   UV 0       |  [==|==] |  [icon]  94%    [icon]   91%
    #  [  icon  ]   AQI 26     |  LO 44°  |  [icon]  UV 0   [icon]   UV 2
    #
    #  (FL = feels like; forecast times are orange in daylight, purple after dark)

    def draw(self, canvas: Canvas) -> int:
        data = self.data
        if data is None:
            return self.draw_status(canvas, f"{self.name} WEATHER".strip().upper())

        x = self._draw_current(canvas, data)
        if not self.forecast:
            return x
        return self._draw_forecast(canvas, data, self._divider(canvas, x))

    @staticmethod
    def _divider(canvas: Canvas, x: int) -> int:
        """A thin vertical line after x, with space either side; return where to continue."""
        x += DIVIDER_GAP
        for y in range(2, canvas.height - 2):
            canvas.set_pixel(x, y, DIVIDER)
        return x + 1 + DIVIDER_GAP

    @staticmethod
    def _text(canvas: Canvas, parts: list[tuple[str, Color]], x: int, line: int) -> int:
        """Draw colored pieces of text one after another on a line; return the width."""
        w = 0
        for text, color in parts:
            w += canvas.draw_text(text, x + w, LINE_Y[line], color, FONT)
        return w

    @staticmethod
    def _icon_column(canvas: Canvas, top_text: str, top_color: Color, icon: str, x: int) -> int:
        """Text on the first line with the weather icon under it, the narrower of the
        two centered on the wider; return the width."""
        text_w = FONT.text_width(top_text)
        w = max(text_w, ICON_W)
        canvas.draw_text(top_text, x + (w - text_w) // 2, LINE_Y[0], top_color, FONT)
        draw_weather_icon(canvas, icon, x + (w - ICON_W) // 2, ICON_Y, ICON_W, ICON_H)
        return w

    def _draw_current(self, canvas: Canvas, data: WeatherData) -> int:
        """Draw current conditions starting at x=0; return the right edge."""
        icon, label = describe(data.code, data.is_day)
        # The city's name over today's icon (or the conditions, if there's no name).
        x = self._icon_column(canvas, (self.name or label).upper(), WHITE, icon, 0) + COL_GAP

        # Temperature and feels like, UV index, air quality.
        widths = [
            self._text(canvas, [(f"{round(data.temp)}°", temp_color(data.temp)), (" FL ", LABEL),
                                (f"{round(data.feels_like)}°", temp_color(data.feels_like))], x, 0),
            self._text(canvas, [("UV ", LABEL), (f"{round(data.uv)}", uv_color(data.uv))], x, 1),
        ]
        if data.aqi is not None:
            widths.append(self._text(canvas, [("AQI ", LABEL), (str(data.aqi), aqi_color(data.aqi))], x, 2))
        x = self._divider(canvas, x + max(widths))

        # Today's high over a low-to-high bar (marking now) over today's low.
        w = max(self._text(canvas, [("HI ", LABEL), (f"{round(data.high)}°", HIGH)], x, 0),
                self._text(canvas, [("LO ", LABEL), (f"{round(data.low)}°", LOW)], x, 2))
        self._draw_range(canvas, data, x, w)
        return x + w

    @staticmethod
    def _draw_range(canvas: Canvas, data: WeatherData, x: int, w: int) -> None:
        """A bar from today's low (blue) to high (orange) with a white tick at the current temp."""
        top = LINE_Y[1] + FONT.cap_top
        bar_y, bar_h = top + 2, FONT.cap_height - 4
        for i in range(w):
            k = i / max(1, w - 1)
            color = tuple(round(a + (b - a) * k) for a, b in zip(LOW, HIGH))
            canvas.fill_rect(x + i, bar_y, 1, bar_h, color)  # type: ignore[arg-type]
        span = max(0.1, data.high - data.low)
        k = min(1.0, max(0.0, (data.temp - data.low) / span))
        canvas.fill_rect(x + round(k * (w - 1)), top, 1, FONT.cap_height, WHITE)

    def _draw_forecast(self, canvas: Canvas, data: WeatherData, left: int) -> int:
        """Draw forecast blocks starting at x=left; return the right edge.

        Each block: time    temp
                    [icon]  chance of rain/snow
                    [icon]  UV index
        """
        x = left
        for i, (t, hour) in enumerate(self.forecast_slots(data, SLOT_COUNT)):
            if i:
                x += SLOT_GAP
            icon, _ = describe(hour.code, hour.is_day)
            hour_color = DAY_HOUR if hour.is_day else NIGHT_HOUR
            x += self._icon_column(canvas, hour_label(t.hour), hour_color, icon, x) + 5
            wet = SNOW if hour.code in SNOW_CODES else RAIN
            x += max(
                self._text(canvas, [(f"{round(hour.temp)}°", temp_color(hour.temp))], x, 0),
                self._text(canvas, [(f"{hour.rain}%", wet)], x, 1),
                self._text(canvas, [("UV ", LABEL), (f"{round(hour.uv)}", uv_color(hour.uv))], x, 2),
            )
        return x
