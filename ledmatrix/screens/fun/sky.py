"""What the sky's doing at home right now, for the pixel-art scenes that follow the weather
(the farm, the lake, the cozy window...): rain or snow, clouds, wind, the temperature, day
or night, the season and the moon's phase.

The weather comes from Open-Meteo (free, no key) for the first weather city. It's checked
every 15 minutes and kept in assets/cache/sky.json, so a scene can use it straight away.
Sunrise and sunset are worked out from the city's location. With no city or no internet
the scenes go by the clock and the calendar: the season's usual look.

Each scene can also be set to one look (a hot summer day, snowing, a thunderstorm...) and
one time of day on its own screen. To try a look on every scene at once:
    python run.py --screens art/farm --weather snow --time night
"""

from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from ...config import ROOT

URL = "https://api.open-meteo.com/v1/forecast"
CACHE = ROOT / "assets" / "cache" / "sky.json"
FRESH = 15 * 60          # seconds before the weather is checked again
STALE = 3 * 3600         # older than this, it's not used (the season's usual look instead)

LOOKS = {
    "live": "The real weather right now",
    "summer": "A hot, sunny summer day",
    "spring": "A mild spring day",
    "fall": "A crisp fall day",
    "winter": "Cold and clear, snow on the ground",
    "cloudy": "Cloudy",
    "rain": "Rain",
    "snow": "Snowing",
    "storm": "Thunderstorm",
    "fog": "Fog",
}
TIMES = {"live": "The real time of day", "day": "Daytime", "sunset": "Sunset", "night": "Night"}

# Set from the command line (run.py --weather / --time): every scene shows this.
forced_look = ""
forced_time = ""

TYPICAL_TEMP = {"winter": 26.0, "spring": 58.0, "summer": 80.0, "fall": 54.0}
CLOUDS = {"clear": 0.15, "cloudy": 0.95, "rain": 0.9, "snow": 0.9, "storm": 1.0, "fog": 0.5}


@dataclass
class Sky:
    kind: str = "clear"        # clear, cloudy, rain, snow, storm, fog
    clouds: float = 0.15       # how much of the sky is covered, 0-1
    amount: float = 0.0        # how hard it's raining or snowing, 0-1
    temp: float = 60.0         # °F
    wind: float = 5.0          # mph
    wind_from: float = 270.0   # degrees: where it blows from (270 = from the west)
    phase: str = "day"         # night, dawn, day, dusk
    sun: float = 0.5           # day: 0 at sunrise .. 1 at sunset; night: 0 at dusk .. 1 at dawn
    season: str = "summer"     # winter, spring, summer, fall
    moon: float = 0.5          # the moon's phase: 0 new, 0.5 full
    month: int = 6
    live: bool = False         # from the real weather

    @property
    def night(self) -> bool:
        return self.phase == "night"

    @property
    def cold(self) -> bool:
        return self.temp <= 32

    @property
    def hot(self) -> bool:
        return self.temp >= 85

    @property
    def wet(self) -> bool:
        return self.kind in ("rain", "storm")

    @property
    def snowy_ground(self) -> bool:
        return self.kind == "snow" or (self.season == "winter" and self.temp <= 36)

    @property
    def frozen(self) -> bool:
        """Cold enough for the lake to be frozen."""
        return self.season == "winter" and self.temp <= 32

    @property
    def warm_night(self) -> bool:
        """Fireflies weather."""
        return self.night and self.season == "summer" and self.temp >= 58 and not self.wet

    @property
    def drift(self) -> float:
        """The wind across the panel, pixels a second (+ = to the right)."""
        return -math.sin(math.radians(self.wind_from)) * self.wind * 0.6


# -- the weather -------------------------------------------------------------------------------

_lock = threading.Lock()
_data: dict | None = None


def _cached() -> dict:
    global _data
    if _data is None:
        try:
            _data = json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _data = {}
    return _data


def refresh(lat: float | None, lon: float | None) -> None:
    """Check the weather at (lat, lon) if what's kept is older than 15 minutes. Raises
    when it can't (no internet): the scenes carry on with what they have."""
    global _data
    if lat is None or lon is None:
        return
    place = [round(float(lat), 2), round(float(lon), 2)]
    with _lock:
        d = _cached()
        if d.get("place") == place and time.time() - d.get("at", 0) < FRESH:
            return
        query = urllib.parse.urlencode({
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m",
            "temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "timezone": "auto",
        })
        with urllib.request.urlopen(f"{URL}?{query}", timeout=15) as resp:
            cur = json.load(resp)["current"]
        _data = {"at": time.time(), "place": place, "code": int(cur.get("weather_code") or 0),
                 "temp": cur.get("temperature_2m"), "clouds": cur.get("cloud_cover"),
                 "wind": cur.get("wind_speed_10m"), "wind_from": cur.get("wind_direction_10m")}
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(_data), encoding="utf-8")
        except OSError:
            pass


def _kind(code: int) -> tuple[str, float]:
    """A WMO weather code -> (kind, how hard it's coming down)."""
    if code in (45, 48):
        return "fog", 0.0
    if code in (95, 96, 99):
        return "storm", 0.85
    rain = {51: .2, 53: .3, 55: .4, 56: .3, 57: .4, 61: .4, 63: .65, 65: 1.0, 66: .45, 67: .7,
            80: .4, 81: .65, 82: 1.0}
    if code in rain:
        return "rain", rain[code]
    snow = {71: .35, 73: .65, 75: 1.0, 77: .3, 85: .5, 86: .9}
    if code in snow:
        return "snow", snow[code]
    return ("cloudy", 0.0) if code == 3 else ("clear", 0.0)


# -- the sun, the moon and the season -----------------------------------------------------------

def season_of(month: int, lat: float) -> str:
    north = ["winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer",
             "fall", "fall", "fall", "winter"][month - 1]
    if lat >= 0:
        return north
    return {"winter": "summer", "summer": "winter", "spring": "fall", "fall": "spring"}[north]


def moon_phase(when: datetime) -> float:
    """0 = new moon, 0.5 = full, back to 1."""
    known_new = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    days = (when.astimezone(timezone.utc) - known_new).total_seconds() / 86400
    return (days / 29.530588853) % 1.0


def sun_times(lat: float, lon: float, day: date) -> tuple[datetime, datetime]:
    """Sunrise and sunset on this day, in this computer's local time (within a few minutes)."""
    n = day.timetuple().tm_yday
    decl = math.radians(23.44) * math.sin(math.tau * (n - 81) / 365)
    phi = math.radians(lat)
    x = (math.sin(math.radians(-0.83)) - math.sin(phi) * math.sin(decl)) / (math.cos(phi) * math.cos(decl))
    half = math.degrees(math.acos(max(-1.0, min(1.0, x)))) / 15          # hours from noon to sunset
    b = math.tau * (n - 81) / 364
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)   # minutes
    noon = 12 - lon / 15 - eot / 60                                         # UTC hours
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    rise = (base + timedelta(hours=noon - half)).astimezone().replace(tzinfo=None)
    sets = (base + timedelta(hours=noon + half)).astimezone().replace(tzinfo=None)
    return rise, sets


def _phase(now: datetime, lat: float, lon: float) -> tuple[str, float]:
    rise, sets = sun_times(lat, lon, now.date())
    dawn0, dawn1 = rise - timedelta(minutes=35), rise + timedelta(minutes=30)
    dusk0, dusk1 = sets - timedelta(minutes=40), sets + timedelta(minutes=30)
    if dawn0 <= now < dawn1:
        return "dawn", 0.0
    if dawn1 <= now < dusk0:
        return "day", (now - rise) / (sets - rise)
    if dusk0 <= now < dusk1:
        return "dusk", 1.0
    start, end = (dusk1, dawn0 + timedelta(days=1)) if now >= dusk1 else (dusk1 - timedelta(days=1), dawn0)
    return "night", max(0.0, min(1.0, (now - start) / (end - start)))


# -- putting it together -----------------------------------------------------------------------

def current(lat: float | None = None, lon: float | None = None, look: str = "live", when: str = "live",
            now: datetime | None = None) -> Sky:
    """The sky for a scene: the real one at (lat, lon), or the look and time picked."""
    look, when = forced_look or look, forced_time or when
    now = now or datetime.now()
    d = _cached()
    if lat is None or lon is None:                 # no weather city: about here, by the clock
        offset = (datetime.now().astimezone().utcoffset() or timedelta()).total_seconds() / 3600
        lat, lon, d = 40.0, offset * 15, {}
    elif d.get("place") != [round(float(lat), 2), round(float(lon), 2)]:
        d = {}                                     # kept for another city (it was changed)
    sky = Sky(season=season_of(now.month, lat), month=now.month, moon=moon_phase(now.astimezone()))
    sky.temp = TYPICAL_TEMP[sky.season]
    if d and time.time() - d.get("at", 0) < STALE:
        sky.kind, sky.amount = _kind(int(d.get("code") or 0))
        sky.clouds = d["clouds"] / 100 if isinstance(d.get("clouds"), (int, float)) else CLOUDS[sky.kind]
        if sky.kind != "clear":
            sky.clouds = max(sky.clouds, CLOUDS[sky.kind])
        for key in ("temp", "wind", "wind_from"):
            if isinstance(d.get(key), (int, float)):
                setattr(sky, key, float(d[key]))
        sky.live = True
    sky.phase, sky.sun = _phase(now, lat, lon)
    _apply_look(sky, look)
    if when == "day":
        sky.phase, sky.sun = "day", 0.45
    elif when == "sunset":
        sky.phase, sky.sun = "dusk", 1.0
    elif when == "night":
        sky.phase, sky.sun = "night", 0.5
    return sky


def _apply_look(sky: Sky, look: str) -> None:
    if look in ("", "live") or look not in LOOKS:
        return
    sky.live = False
    winter = sky.season == "winter"
    presets = {
        "summer": dict(kind="clear", clouds=0.1, amount=0.0, temp=90.0, season="summer", wind=4.0),
        "spring": dict(kind="clear", clouds=0.35, amount=0.0, temp=62.0, season="spring", wind=8.0),
        "fall": dict(kind="clear", clouds=0.3, amount=0.0, temp=52.0, season="fall", wind=10.0),
        "winter": dict(kind="clear", clouds=0.2, amount=0.0, temp=18.0, season="winter", wind=6.0),
        "cloudy": dict(kind="cloudy", clouds=0.95, amount=0.0),
        "rain": dict(kind="rain", clouds=0.95, amount=0.65, temp=50.0, season="spring" if winter else sky.season,
                     wind=10.0),
        "snow": dict(kind="snow", clouds=0.95, amount=0.65, temp=26.0, season="winter", wind=8.0),
        "storm": dict(kind="storm", clouds=1.0, amount=0.85, temp=74.0, season="summer" if winter else sky.season,
                      wind=20.0),
        "fog": dict(kind="fog", clouds=0.5, amount=0.0, temp=46.0 if not winter else 30.0, wind=2.0),
    }
    for key, value in presets[look].items():
        setattr(sky, key, value)
