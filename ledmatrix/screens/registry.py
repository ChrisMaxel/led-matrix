"""Every screen you can put in config.toml's [[screens]] list, grouped by category.

Names can be written short ("weather") or with their category
("convenience/weather"). Each screen reads its own settings from config.toml.
"""

from __future__ import annotations

import os
from typing import Callable

from ..colors import hex_color
from .base import Screen
from .convenience.alerts import WeatherAlertScreen
from .convenience.calendar import CalendarScreen
from .convenience.printer import PrinterScreen
from .convenience.traffic import TrafficScreen
from .convenience.weather import WeatherScreen
from .entertainment.spotify import SpotifyScreen
from .entertainment.steam import SteamSalesScreen
from .finance.stocks import StocksScreen
from .general.bible import BibleVerseScreen
from .general.status import StatusScreen
from .general.text import TextScreen
from .general.worldmap import WorldMapScreen
from .sports.football.college import CollegeScoresScreen
from .sports.football.playoffs import PlayoffScreen
from .sports.football.redzone import RedZoneScreen
from .sports.team import LiveScoreScreen, TeamScreen
from .sports.news import TeamNewsScreen

Factory = Callable[[dict, str], list[Screen]]  # (config, argument after ":") -> screens


# -- general -------------------------------------------------------------------

def _text(cfg: dict, arg: str) -> list[Screen]:
    t = cfg.get("text", {})
    return [TextScreen(t.get("message", "Hello World!"), hex_color(t.get("color"), (0, 200, 255)))]


def _worldmap(cfg: dict, arg: str) -> list[Screen]:
    m = cfg.get("worldmap", {})
    marker = None
    if m.get("marker", True):  # mark home: the first weather city, unless set here
        city = (cfg.get("weather", {}).get("cities") or [{}])[0]
        lat, lon = m.get("latitude", city.get("latitude")), m.get("longitude", city.get("longitude"))
        marker = (lat, lon) if lat is not None and lon is not None else None
    return [WorldMapScreen(m.get("width", 128), marker, m.get("show_sun", True))]


def _bible(cfg: dict, arg: str) -> list[Screen]:
    b = cfg.get("bible", {})
    return [BibleVerseScreen(b.get("version", "NIV"), b.get("icon", ""))]


def _home(cfg: dict) -> tuple[float | None, float | None]:
    """Home coordinates: the first weather city."""
    city = (cfg.get("weather", {}).get("cities") or [{}])[0]
    return city.get("latitude"), city.get("longitude")


def _alerts(cfg: dict, arg: str) -> list[Screen]:
    a = cfg.get("alerts", {})
    lat, lon = _home(cfg)
    lat, lon = a.get("latitude", lat), a.get("longitude", lon)
    if lat is None or lon is None:
        raise ValueError("weather alerts need a location: add a [[weather.cities]] entry in config.toml")
    return [WeatherAlertScreen(lat, lon, a.get("min_severity", "Severe"))]


# -- convenience ---------------------------------------------------------------

def _weather(cfg: dict, arg: str) -> list[Screen]:
    """'weather' = every city in config.toml; 'weather:naples' = just that one."""
    w = cfg.get("weather", {})
    cities = w.get("cities") or [{"name": w.get("name", ""), "latitude": w.get("latitude", 33.9526),
                                  "longitude": w.get("longitude", -84.5499)}]  # older single-city config
    chosen = [c for c in cities if not arg or c.get("name", "").lower() == arg]
    if not chosen:
        names = ", ".join(c.get("name", "?") for c in cities)
        raise ValueError(f"no weather city named {arg!r} (cities: {names})")
    return [WeatherScreen(c["latitude"], c["longitude"], c.get("name", ""), c.get("forecast", True))
            for c in chosen]


def _traffic(cfg: dict, arg: str) -> list[Screen]:
    """'traffic' = every route in config.toml; 'traffic:work' = just that one."""
    t = cfg.get("traffic", {})
    key = t.get("api_key") or os.environ.get("TOMTOM_API_KEY", "")
    routes = [r for r in t.get("routes", []) if not arg or r.get("name", "").lower() == arg]
    if not routes:
        names = ", ".join(r.get("name", "?") for r in t.get("routes", [])) or "none in config.toml"
        raise ValueError(f"no traffic route named {arg!r} (routes: {names})")
    return [TrafficScreen(r, key, t.get("refresh_minutes", 5)) for r in routes]


def _printer(cfg: dict, arg: str) -> list[Screen]:
    p = cfg.get("printer", {})
    return [PrinterScreen(p.get("host", ""), p.get("serial", ""), p.get("access_code", ""),
                          p.get("name", "A1"), p.get("show_finished_minutes", 30))]


def _calendar(cfg: dict, arg: str) -> list[Screen]:
    c = cfg.get("calendar", {})
    return [CalendarScreen(c.get("calendars", []), c.get("days", 7), c.get("max_events", 20))]


# -- entertainment -------------------------------------------------------------

def _spotify(cfg: dict, arg: str) -> list[Screen]:
    s = cfg.get("spotify", {})
    return [SpotifyScreen(s.get("client_id", ""), s.get("client_secret", ""))]


def _steam(cfg: dict, arg: str) -> list[Screen]:
    s = cfg.get("steam", {})
    return [SteamSalesScreen(s.get("count", 3), s.get("country", "us"))]


# -- finance -------------------------------------------------------------------

def _stocks(cfg: dict, arg: str) -> list[Screen]:
    s = cfg.get("stocks", {})
    tickers = s.get("tickers") or ["AAPL", "MSFT", "NVDA"]
    if arg:  # "stocks:aapl+msft" = just these
        tickers = arg.upper().split("+")
    return [StocksScreen(tickers, s.get("names"), s.get("logos"), s.get("refresh_minutes", 15))]


def _team(sport: str, league: str, abbr: str, **options) -> list[Screen]:
    """A team's screen, plus its compact live score that shows between the other
    screens while a game is on."""
    team = TeamScreen(sport, league, abbr, **options)
    return [team, LiveScoreScreen(team)]


# -- catalog -------------------------------------------------------------------

CATALOG: dict[str, dict[str, Factory]] = {
    "general": {
        "text": _text,
        "worldmap": _worldmap,
        "bible": _bible,
        "status": lambda cfg, arg: [StatusScreen()],
    },
    "convenience": {
        "weather": _weather,
        "traffic": _traffic,
        "calendar": _calendar,
        "printer": _printer,
        "alerts": _alerts,
    },
    "entertainment": {
        "spotify": _spotify,
        "steam": _steam,
    },
    "finance": {
        "stocks": _stocks,
    },
    "sports/football": {
        "packers": lambda cfg, arg: _team("football", "nfl", "gb"),
        "packers-news": lambda cfg, arg: [TeamNewsScreen(
            "football", "nfl", "gb", "Packers",
            max_age_hours=cfg.get("news", {}).get("max_age_hours", 24))],
        "playoffs": lambda cfg, arg: [PlayoffScreen("NFC", highlight="GB")],
        "playoffs-afc": lambda cfg, arg: [PlayoffScreen("AFC")],
        "redzone": lambda cfg, arg: [RedZoneScreen(simulate=False)],
        "redzone-sim": lambda cfg, arg: [RedZoneScreen(demo=True)],
        "college": lambda cfg, arg: [CollegeScoresScreen(
            cfg.get("college", {}).get("max_games", 12),
            cfg.get("college", {}).get("ranked_only", True))],
    },
    "sports/baseball": {
        "brewers": lambda cfg, arg: _team("baseball", "mlb", "mil", name="BREWERS",
                                          leaders=False, preview=False, record=True),
    },
}


def build(name: str, cfg: dict) -> list[Screen]:
    """'convenience/traffic:work' -> [TrafficScreen], with config.toml [speeds] applied."""
    full, _, arg = name.strip().lower().partition(":")
    category, _, short = full.rpartition("/")
    for cat, screens in CATALOG.items():
        if short in screens and category in ("", cat):
            made = screens[short](cfg, arg)
            speeds = {k.lower().rpartition("/")[2]: float(v) for k, v in cfg.get("speeds", {}).items()}
            for s in made:
                route = getattr(s, "name", "").lower() if short in ("traffic", "weather") else ""
                s.speed = speeds.get(f"{short}:{route}") if route else None
                s.speed = s.speed or speeds.get(short)
            return made
    raise ValueError(f"unknown screen {name!r}. Available:\n{describe()}")


def describe() -> str:
    lines = []
    for cat, screens in CATALOG.items():
        lines.append(f"  {cat}/")
        lines += [f"      {cat}/{n}" for n in screens]
    return "\n".join(lines)


def catalog_names() -> list[str]:
    """Every screen by its full name, e.g. "convenience/traffic"."""
    return [f"{cat}/{short}" for cat, screens in CATALOG.items() for short in screens]
