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
from .sports.scores import BASKETBALL_LEAGUES, LeagueScoresScreen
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



def _clocks(cfg: dict, arg: str) -> list[Screen]:
    from .general.clocks import ClocksScreen

    c = cfg.get("clocks", {})
    clocks = [x for x in c.get("clocks", []) if isinstance(x, dict)] or [
        {"name": "Here", "zone": "local"}, {"name": "London", "zone": "Europe/London"},
        {"name": "Tokyo", "zone": "Asia/Tokyo"}]
    return [ClocksScreen(clocks, c.get("hour24", False))]


def _daily(cfg: dict, arg: str) -> list[Screen]:
    from .general.daily import DailyScreen

    d = cfg.get("daily", {})
    keys = {"word": "word", "quote": "quote", "flag": "flag", "history": "history",
            "sports_history": "sports", "trivia": "trivia", "phrase": "language"}
    out: list[Screen] = []
    for key, topic in keys.items():          # one screen per topic, each with its own speed
        if not d.get(key, True) or (arg and arg not in (key, topic)):
            continue
        s = DailyScreen([topic], d.get("language", "es"))
        s.name = topic
        if d.get(f"{key}_speed"):
            s.speed, s.item_speed = float(d[f"{key}_speed"]), True
        out.append(s)
    return out


def _launches(cfg: dict, arg: str) -> list[Screen]:
    from .general.launches import LaunchesScreen

    l = cfg.get("launches", {})
    return [LaunchesScreen(l.get("count", 3), l.get("providers", "SpaceX, NASA, Rocket Lab, Blue Origin, ULA"))]


def _updates(cfg: dict, arg: str) -> list[Screen]:
    from .general.updates import UpdatesScreen

    u = cfg.get("updates", {})
    return [UpdatesScreen(u.get("repo", "ChrisMaxel/led-matrix"), u.get("days", 3), always=u.get("always", False))]


def _radar(cfg: dict, arg: str) -> list[Screen]:
    from .convenience.radar import RadarScreen

    r = cfg.get("radar", {})
    city = (cfg.get("weather", {}).get("cities") or [{}])[0]
    lat, lon = r.get("latitude", city.get("latitude")), r.get("longitude", city.get("longitude"))
    if lat is None or lon is None:
        raise ValueError("the radar needs a location: add a weather city on the web page")
    return [RadarScreen(lat, lon, r.get("place") or city.get("name", ""), r.get("area", "region"),
                        r.get("frames", 8))]


def _movers(kind: str):
    def make(cfg: dict, arg: str) -> list[Screen]:
        from .finance.movers import MoversScreen

        m = cfg.get("movers", {})
        return [MoversScreen(kind, m.get("count", 16), m.get("refresh_minutes", 15))]
    return make


def _crypto(cfg: dict, arg: str) -> list[Screen]:
    from .finance.crypto import CryptoScreen

    c = cfg.get("crypto", {})
    if arg:                                   # "finance/crypto:btc+doge" = just these
        coins = arg.upper().split("+")
    else:
        coins = (c.get("coins") or []) if c.get("mode", "top") == "pick" else []
    return [CryptoScreen(c.get("top", 3), coins, c.get("chart", True), c.get("refresh_minutes", 5))]


def _pixelart(cfg: dict, arg: str) -> list[Screen]:
    from .fun.pixelart import ANIMATION_KEYS, PixelArtScreen

    if arg and arg not in ANIMATION_KEYS:     # "fun/pixelart:fire" = just that one
        raise ValueError(f"no animation {arg!r} (pick from {', '.join(ANIMATION_KEYS)})")
    return [PixelArtScreen.from_config(cfg, only=arg)]


def _breaks(cfg: dict, arg: str) -> list[Screen]:
    from .fun.pixelart import PixelArtScreen

    return [PixelArtScreen.breaks_from_config(cfg)]


def _art(key: str) -> Factory:
    """One pixel-art scene as its own screen ("art/farm"), with its own settings."""
    def make(cfg: dict, arg: str) -> list[Screen]:
        from .fun.pixelart import PixelArtScreen

        return [PixelArtScreen.from_config(cfg, only=key)]
    return make


def _art_screens() -> dict[str, Factory]:
    from .fun.pixelart import ANIMATION_KEYS

    return {key: _art(key) for key in ANIMATION_KEYS}


def _race(cfg: dict, arg: str) -> list[Screen]:
    from .fun.race import RaceScreen

    r = cfg.get("race", {})
    return [RaceScreen(arg or r.get("animal", "horses"), r.get("pick_seconds", 10), r.get("runners", 4))]


def _pet(cfg: dict, arg: str) -> list[Screen]:
    from .fun.pet import TRICKS, PetScreen, request

    if arg in TRICKS:                         # "fun/pet:frisbee" = do that trick first
        request(arg)
    return [PetScreen(cfg.get("pet", {}))]


def _train(cfg: dict, arg: str) -> list[Screen]:
    from .fun.train import TrainScreen

    t = cfg.get("train", {})
    return [TrainScreen(t.get("banner", ""), t.get("every", 5))]


def _packers_live(cfg: dict, arg: str) -> list[Screen]:
    from .sports.football.scoreboard import LiveScoreboardScreen

    s = cfg.get("scoreboard", {})
    return [LiveScoreboardScreen("GB", "PACKERS", s.get("only_live", False))]


def _nfl_scores(cfg: dict, arg: str) -> list[Screen]:
    from .sports.scores import FootballScoresScreen

    n = cfg.get("nfl_scores", {})
    return [FootballScoresScreen(n.get("max_games", 16), n.get("live_only", False))]


def _basketball(cfg: dict, arg: str) -> list[Screen]:
    """One screen per league that's turned on; "sports/basketball:nba" = just the NBA."""
    b = cfg.get("basketball", {})
    defaults = {"nba": True, "wnba": True, "college_men": True, "college_women": False}
    picked = [arg] if arg else [k for k in BASKETBALL_LEAGUES if b.get(k, defaults[k])]
    if arg and arg not in BASKETBALL_LEAGUES:
        raise ValueError(f"no basketball league {arg!r} (pick from {', '.join(BASKETBALL_LEAGUES)})")
    out: list[Screen] = []
    for key in picked:
        league, label = BASKETBALL_LEAGUES[key]
        out.append(LeagueScoresScreen("basketball", league, label, b.get("max_games", 12),
                                      ranked_only=key.startswith("college") and b.get("ranked_only", True),
                                      live_only=b.get("live_only", False)))
    return out


def _tennis(cfg: dict, arg: str) -> list[Screen]:
    from .sports.tennis import TennisScreen

    t = cfg.get("tennis", {})
    return [TennisScreen(t.get("grand_slams_only", True), t.get("doubles", False), t.get("max_matches", 12),
                         t.get("headshots", True))]


# -- catalog -------------------------------------------------------------------

CATALOG: dict[str, dict[str, Factory]] = {
    "general": {
        "text": _text,
        "worldmap": _worldmap,
        "bible": _bible,
        "clocks": _clocks,
        "daily": _daily,
        "launches": _launches,
        "updates": _updates,
        "status": lambda cfg, arg: [StatusScreen()],
    },
    "convenience": {
        "weather": _weather,
        "radar": _radar,
        "alerts": _alerts,
        "traffic": _traffic,
        "calendar": _calendar,
    },
    "entertainment": {
        "spotify": _spotify,
        "steam": _steam,
    },
    "finance": {
        "stocks": _stocks,
        "gainers": _movers("gainers"),
        "losers": _movers("losers"),
        "most-active": _movers("active"),
        "market-cap": _movers("market-cap"),
        "crypto": _crypto,
    },
    "fun": {
        "pixelart": _pixelart,
        "breaks": _breaks,
        "race": _race,
        "pet": _pet,
        "train": _train,
    },
    # Each pixel-art scene on its own: "art/farm", "art/city"...
    "art": _art_screens(),
    "sports": {
        "basketball": _basketball,
        "tennis": _tennis,
    },
    "sports/football": {
        "packers": lambda cfg, arg: _team("football", "nfl", "gb"),
        "packers-live": _packers_live,
        "packers-news": lambda cfg, arg: [TeamNewsScreen(
            "football", "nfl", "gb", "Packers",
            max_age_hours=cfg.get("news", {}).get("max_age_hours", 24))],
        "nfl-scores": _nfl_scores,
        "playoffs": lambda cfg, arg: [PlayoffScreen("NFC", highlight="GB")],
        "playoffs-afc": lambda cfg, arg: [PlayoffScreen("AFC")],
        "redzone": lambda cfg, arg: [RedZoneScreen()],
        "college": lambda cfg, arg: [CollegeScoresScreen(
            cfg.get("college", {}).get("max_games", 12),
            cfg.get("college", {}).get("ranked_only", True))],
    },
    "sports/baseball": {
        "brewers": lambda cfg, arg: _team("baseball", "mlb", "mil", name="BREWERS",
                                          leaders=False, preview=False, record=True),
    },
}

# Screens that were taken out: their [[screens]] entries are skipped quietly (and removed
# from config.toml by ledmatrix.config_update).
RETIRED = {"printer", "redzone-sim"}


def build(name: str, cfg: dict) -> list[Screen]:
    """'convenience/traffic:work' -> [TrafficScreen], with config.toml [speeds] applied."""
    full, _, arg = name.strip().lower().partition(":")
    category, _, short = full.rpartition("/")
    if short in RETIRED:
        return []
    for cat, screens in CATALOG.items():
        if short in screens and category in ("", cat):
            made = screens[short](cfg, arg)
            speeds = {k.lower().rpartition("/")[2]: float(v) for k, v in cfg.get("speeds", {}).items()}
            for s in made:
                route = str(getattr(s, "name", "")).lower() if short in ("traffic", "weather") else ""
                own = s.speed if getattr(s, "item_speed", False) else None   # e.g. a Daily topic's speed
                s.speed = speeds.get(f"{short}:{route}") if route else None
                s.speed = own or s.speed or speeds.get(short)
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
