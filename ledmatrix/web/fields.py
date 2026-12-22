"""Each screen's own settings, as the web page shows them under that screen, and the
checks on what the page sends back before it goes into config.toml.

SECTIONS: config.toml section -> its fields. SCREENS: screen -> its title, the section
it reads, and a note. To put a new setting on the page, add a field here.
"""

from __future__ import annotations

import re

from ..icons import MONO_ICONS
from ..logos import ASSET_DIR, MY_ICON_DIR
from ..schedule import days_value, parse_days, parse_time
from ..screens.general.clocks import ZONES


class Invalid(ValueError):
    """What the page sent can't be saved (the message says why)."""


def f(key: str, label: str, kind: str = "text", default=None, **extra) -> dict:
    """kind: text, secret (hidden while typing), int, bool, select, color, tickers,
    location (latitude + longitude, found by city or ZIP), list (one form per item),
    map (rows of key = value, e.g. a ticker and the name to show for it), lines (a list
    of short texts, one per line), times (days and times, like a screen's schedule)."""
    if default is None:
        default = {"bool": False, "int": 0, "list": [], "tickers": [], "map": {}, "lines": [],
                   "times": []}.get(kind, "")
    return {"key": key, "label": label, "kind": kind, "default": default, **extra}


ICON_HELP = ("A built-in icon (car, house, briefcase...), a PNG in assets/icons or assets/my-icons, any word "
             "to find an emoji (pizza; ◀ ▶ step through the matches), or site:company.com for a website's icon.")

# The football stadium's home colors (screens/fun/places.py TEAM_COLORS).
STADIUM_COLORS = {"green-gold": "Green and gold", "blue-orange": "Blue and orange", "red-gold": "Red and gold",
                  "navy-silver": "Navy and silver", "purple-gold": "Purple and gold",
                  "black-orange": "Black and orange", "red-white": "Red and white", "blue-silver": "Blue and silver"}


def _pixelart_fields() -> list[dict]:
    """A tick and a time for every animation (the Pixel art mix), and each scene's own
    settings (own=True: shown only on that scene's own screen, art/<name>)."""
    from ..screens.fun.pixelart import ANIMATION_KEYS, DEFAULT_OFF, TITLES, WEATHER
    from ..screens.fun.sky import LOOKS, TIMES

    # pick: a tick in the page's compact list of animations, with its seconds box beside it.
    out = []
    for k in ANIMATION_KEYS:
        title = TITLES[k]
        out.append(f(k, title + (" (below)" if k == "gifs" else ""), "bool", k not in DEFAULT_OFF,
                     pick=True, seconds_key=f"{k}_seconds"))
        out.append(f(f"{k}_seconds", f"{title}: seconds (0 = the usual)", "int", 0, min=0, max=3600, inline=True))
        if k in WEATHER:
            out.append(f(f"{k}_look", "Weather", "select", "live", options=list(LOOKS), labels=LOOKS, own=True))
            out.append(f(f"{k}_time", "Time of day", "select", "live", options=list(TIMES), labels=TIMES, own=True))
        if k == "stadium":
            out.append(f("stadium_colors", "Home team's colors", "select", "green-gold",
                         options=list(STADIUM_COLORS), labels=STADIUM_COLORS, own=True))
    return out


def _breaks_fields() -> list[dict]:
    """Pixel art between screens: how long, how often, and a tick for each animation."""
    from ..screens.fun.pixelart import ANIMATION_KEYS, DEFAULT_OFF, TITLES

    return [f("seconds", "Seconds each one plays", "int", 8, min=3, max=120),
            f("every", "Comes on after every how many screens", "int", 1, min=1, max=20)] + \
           [f(k, TITLES[k] + (" (the mix's GIF links)" if k == "gifs" else ""), "bool",
              k not in DEFAULT_OFF, pick=True) for k in ANIMATION_KEYS]


ART_NOTES = {
    "aquarium": "Fish, a shark, a submarine and treasure, with bubbles before and after.",
    "fire": "A crackling fireplace.",
    "life": "Conway's Game of Life, in color.",
    "code": "Green code raining down the panel.",
    "lava": "A lava lamp's slow blobs.",
    "city": "A city drifting by: windows coming on and off, traffic, the look you pick.",
    "mountains": "Mountain ranges sliding past: by day, at sunset or under the stars (the real time).",
    "beach": "The sun setting over the ocean, palms, a sailboat and gulls.",
    "desert": "The desert at night: a huge moon, shooting stars, a tumbleweed.",
    "winter": "A snowy village at night, chimneys smoking.",
    "aurora": "The northern lights over a pine forest and a still lake.",
    "synthwave": "An 80s sunset over a neon grid.",
    "farm": "A red barn and silo, the farmhouse, a windmill turning with the wind, cows out in good "
            "weather, a tractor in summer and fall.",
    "lake": "A cabin on a lake: the trees mirrored in the water, a canoe and a loon in summer, frozen over "
            "with an ice-fishing shack and a skater in a cold winter.",
    "garden": "Tulips in spring, sunflowers and bees in summer, pumpkins in fall, a snowman in winter; "
              "puddles in the rain, the sprinkler on a hot day.",
    "campfire": "A crackling fire, two campers roasting marshmallows (in the tent when it rains), an owl, "
                "shooting stars and fireflies.",
    "roadtrip": "A station wagon on the highway: hills and telephone poles rushing past, a sign for home, "
                "headlights after dark.",
    "window": "Inside looking out: rain down the glass, frost when it's freezing, a sunbeam, a cat on the "
              "sill, the lamp after dark, the real time on the clock.",
    "stadium": "A packed stadium: the wave, camera flashes, the lights, a play on the field and fireworks "
               "on a touchdown.",
    "lighthouse": "A lighthouse on the rocks: waves breaking (bigger in the wind), a ship and gulls by day, "
                  "the beam sweeping round after dark and in fog.",
    "fireworks": "A fireworks show over the water. Red, white and blue on the Fourth of July; gold and "
                 "silver at New Year.",
    "deepsea": "Glowing jellyfish, an anglerfish, a little submarine, plankton and tube worms.",
    "runner": "A little robot running through an endless level, hopping crates and grabbing coins.",
    "space": "Two starfighter squadrons dogfighting, and a capital ship drifting past now and then.",
    "aliens": "An arcade attract screen: rows of aliens marching down while a cannon picks them off.",
    "bounce": "The LED MATRIX logo bouncing around; hitting a corner exactly sets off a celebration.",
    "gifs": "Your own GIFs: put .gif files in assets/my-gifs, or add links.",
}
WEATHER_NOTE = (" It follows the real weather at the first weather city: rain, snow, fog, storms, wind, "
                "the season's colors, day and night. Or pick one look below.")


def _art_screens() -> dict[str, dict]:
    """Each pixel-art scene as its own screen (art/farm...), showing just its own settings."""
    from ..screens.fun.pixelart import ANIMATION_KEYS, TITLES, WEATHER

    out = {}
    for k in ANIMATION_KEYS:
        keys = [f"{k}_look", f"{k}_time"] if k in WEATHER else []
        keys.append(f"{k}_seconds")
        keys += {"city": ["city_style"], "stadium": ["stadium_colors"], "gifs": ["tile_gifs", "gif_links"]}.get(k, [])
        out[k] = {"title": TITLES[k], "section": "pixelart", "fields": keys,
                  "note": ART_NOTES.get(k, "") + (WEATHER_NOTE if k in WEATHER else "")}
    return out


def icon_names() -> list[str]:
    files = {p.stem for folder in (MY_ICON_DIR, ASSET_DIR / "icons") for p in folder.glob("*.png")
             if not p.stem.endswith("-original")}
    return sorted(files) + sorted(MONO_ICONS)


SECTIONS: dict[str, list[dict]] = {
    "text": [
        f("message", "Message", default="Hello World!", max=200),
        f("color", "Color", "color", "00c8ff"),
    ],
    "worldmap": [
        f("width", "Width (pixels)", "int", 128, min=64, max=512),
        f("marker", "Mark home (the first weather city)", "bool", True),
        f("show_sun", "Show where the sun is overhead", "bool", True),
    ],
    "bible": [
        f("version", "Translation (for the backup source)", default="NIV", max=12,
          suggest=["NIV", "ESV", "KJV", "NKJV", "NLT", "NASB", "CSB", "AMP", "MSG"]),
        f("icon", "Your own logo (blank = the Bible App's)", max=100, suggest="icons", icon=True, help=ICON_HELP),
    ],
    "alerts": [
        f("min_severity", "Show alerts at least this serious", "select", "Severe",
          options=["Minor", "Moderate", "Severe", "Extreme"],
          help="Severe = warnings (tornado, severe thunderstorm...). Moderate also shows most watches and advisories."),
    ],
    "weather": [
        f("cities", "Cities", "list", item=[
            f("name", "Name on the panel", required=True, unique=True, max=24),
            f("location", "Location", "location", required=True),
            f("forecast", "Show the forecast (off = current conditions only)", "bool", True),
        ], add="Add city", noun="city"),
    ],
    "traffic": [
        f("api_key", "TomTom API key (needed for drive times; free at developer.tomtom.com)", "secret", max=200, shared=True),
        f("refresh_minutes", "Check traffic every (minutes)", "int", 5, min=1, max=60, shared=True),
        f("routes", "Routes", "list", item=[
            f("name", "Short name", required=True, unique=True, max=30),
            f("title", "Title on the panel", max=30),
            f("from", "From (street address)", required=True, max=200),
            f("to", "To (street address)", required=True, max=200),
            f("color", "Color", "color", "00c8ff"),
            f("icon", "Logo or icon", default="car", max=100, suggest="icons", icon=True, help=ICON_HELP),
        ], add="Add route", noun="route"),
    ],
    "calendar": [
        f("days", "Days ahead", "int", 7, min=1, max=31),
        f("max_events", "Most events", "int", 20, min=1, max=100),
        f("calendars", "Calendars", "list", item=[
            f("name", "Name", max=30),
            f("url", "Secret address in iCal format", "secret", required=True, max=2000),
            f("color", "Color", "color", "ffffff"),
        ], add="Add calendar", noun="calendar"),
    ],
    "spotify": [
        f("client_id", "Client ID", max=100),
        f("client_secret", "Client secret", "secret", max=100),
    ],
    "steam": [
        f("count", "Games to show", "int", 3, min=1, max=10),
        f("country", "Store region (2-letter country code)", default="us", max=2),
    ],
    "stocks": [
        f("tickers", "Tickers", "tickers",
          help="Separated by commas or spaces. ^GSPC = S&P 500, ^DJI = Dow, ^IXIC = Nasdaq, BTC-USD = Bitcoin."),
        f("refresh_minutes", "Check prices every (minutes)", "int", 15, min=1, max=240),
        f("names", "Names to show instead of the symbol", "map", key_label="Symbol", value_label="Name on the panel",
          key_kind="ticker", max=30, add="Add a name", help="For example BRK-B → BERKSHIRE."),
        f("logos", "Your own logos", "map", key_label="Symbol", value_label="Icon", key_kind="ticker", max=100,
          suggest="icons", add="Add a logo",
          help="A PNG name in assets/icons or assets/my-icons, an emoji word (rocket, rocket#2), or site:company.com."),
    ],
    "news": [
        f("max_age_hours", "Only stories from the last (hours)", "int", 24, min=1, max=168),
    ],
    "college": [
        f("max_games", "Most games", "int", 12, min=1, max=40),
        f("ranked_only", "Only games with a Top 25 team", "bool", True),
    ],
    # -- fun ----------------------------------------------------------------------------
    "pixelart": _pixelart_fields() + [
        f("seconds", "Seconds each one plays (the usual)", "int", 20, min=5, max=3600),
        f("per_turn", "Animations each time it comes around", "int", 1, min=1, max=12),
        f("order", "Order", "select", "shuffle", options=["shuffle", "in order"],
          labels={"shuffle": "Shuffled", "in order": "In the order above"}),
        f("city_style", "City skyline's look", "select", "any",
          options=["any", "neon", "retro", "sunset", "rain"],
          labels={"any": "A different one each time", "neon": "Neon (cyberpunk)",
                  "retro": "Retro night", "sunset": "Sunset", "rain": "Rainy night"}),
        f("tile_gifs", "Repeat small GIFs across the panel", "bool", True),
        f("gif_links", "GIF links (one per line)", "lines", max=500, wide=True,
          help="Links to .gif files, or file names you put in assets/my-gifs/ (every GIF there plays anyway)."),
        f("fun_times", "Fun-only times: only the pixel art, the dog, the train and the race show", "times",
          help="For example weekend mornings. Leave empty to show everything all the time."),
    ],
    "breaks": _breaks_fields(),
    "race": [
        f("animal", "Racers", "select", "horses", options=["horses", "ducks", "both"],
          labels={"horses": "Horses", "ducks": "Rubber ducks", "both": "Take turns"}),
        f("runners", "How many racers", "int", 4, min=2, max=6),
        f("pick_seconds", "Seconds to pick a racer before the start", "int", 10, min=3, max=60),
    ],
    "pet": [
        f("name", "Name", default="Pixel", max=12),
        f("kind", "Pet", "select", "dog", options=["dog", "cat"], labels={"dog": "Dog", "cat": "Cat"}),
        f("every", "Comes by after every how many screens", "int", 3, min=1, max=20),
        f("bedtime", "Bedtime (24-hour clock; it sleeps until it wakes up)", default="21:30", max=5),
        f("wake_up", "Wakes up at", default="07:00", max=5),
    ],
    "train": [
        f("banner", "A banner car (blank = none)", default="", max=30),
        f("every", "Comes by after every how many screens", "int", 5, min=1, max=30),
    ],
    # -- sports ---------------------------------------------------------------------------
    "scoreboard": [
        f("only_live", "Only during Packers games (otherwise it counts down to the next one)", "bool", False),
    ],
    "nfl_scores": [
        f("max_games", "Most games", "int", 16, min=1, max=20),
        f("live_only", "Only games being played right now", "bool", False),
    ],
    "basketball": [
        f("nba", "NBA", "bool", True),
        f("wnba", "WNBA", "bool", True),
        f("college_men", "Men's college", "bool", True),
        f("college_women", "Women's college", "bool", False),
        f("ranked_only", "College: only games with a Top 25 team", "bool", True),
        f("live_only", "Only games being played right now", "bool", False),
        f("max_games", "Most games per league", "int", 12, min=1, max=40),
    ],
    "tennis": [
        f("grand_slams_only", "Only the Grand Slams (off = every ATP and WTA event)", "bool", True),
        f("headshots", "Show the players' photos", "bool", True),
        f("doubles", "Include doubles", "bool", False),
        f("max_matches", "Most matches", "int", 12, min=1, max=40),
    ],
    # -- finance --------------------------------------------------------------------------
    "movers": [
        f("count", "Stocks to show", "int", 16, min=3, max=30),
        f("refresh_minutes", "Check every (minutes)", "int", 15, min=5, max=240),
    ],
    "crypto": [
        f("mode", "Which coins", "select", "top", options=["top", "pick"],
          labels={"top": "The biggest (by market value)", "pick": "The ones I list below"}),
        f("top", "How many of the biggest", "int", 3, min=1, max=20),
        f("coins", "My coins", "tickers", help="Symbols, e.g. BTC, ETH, DOGE, SOL."),
        f("chart", "Show the last 7 days as a little chart", "bool", True),
        f("refresh_minutes", "Check every (minutes)", "int", 5, min=2, max=120),
    ],
    # -- general --------------------------------------------------------------------------
    "clocks": [
        f("hour24", "24-hour clock", "bool", False),
        f("clocks", "Clocks", "list", item=[
            f("name", "Name on the panel", required=True, max=14),
            f("zone", "Time zone", "select", "local", options=[z for z, _ in ZONES], labels=dict(ZONES)),
        ], add="Add a clock", noun="clock"),
    ],
    "daily": [
        f("word", "Word of the day", "bool", True),
        f("word_speed", "Word: scroll speed (0 = the screen's)", "int", 0, min=0, max=200),
        f("quote", "Quote of the day", "bool", True),
        f("quote_speed", "Quote: scroll speed", "int", 0, min=0, max=200),
        f("flag", "Flag of the day", "bool", True),
        f("flag_speed", "Flag: scroll speed", "int", 0, min=0, max=200),
        f("history", "On this day in history", "bool", True),
        f("history_speed", "History: scroll speed", "int", 0, min=0, max=200),
        f("sports_history", "Today in sports history", "bool", True),
        f("sports_history_speed", "Sports history: scroll speed", "int", 0, min=0, max=200),
        f("trivia", "Trivia (the answer comes last)", "bool", True),
        f("trivia_speed", "Trivia: scroll speed", "int", 0, min=0, max=200),
        f("phrase", "A phrase in another language", "bool", True),
        f("phrase_speed", "Phrase: scroll speed", "int", 0, min=0, max=200),
        f("language", "Language for the phrase", "select", "es", options=["es", "fr", "de", "it", "pt"],
          labels={"es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese"}),
    ],
    "launches": [
        f("count", "Launches to show", "int", 3, min=1, max=10),
        f("providers", "Only these (blank = every launch)", default="SpaceX, NASA, Rocket Lab, Blue Origin, ULA",
          max=200, help="Rocket companies or agencies, separated by commas. NASA also matches NASA missions "
                        "on other companies' rockets."),
    ],
    "updates": [
        f("repo", "GitHub project", default="ChrisMaxel/led-matrix", max=100),
        f("days", "Show changes from the last (days)", "int", 3, min=1, max=60),
        f("always", "Show it even when nothing's new (\"software up to date\")", "bool", False),
    ],
    "radar": [
        f("area", "How far around", "select", "region", options=["close", "region", "wide"],
          labels={"close": "Close (about 200 miles across)", "region": "Region (about 400 miles)",
                  "wide": "Wide (about 800 miles)"}),
        f("frames", "Radar pictures in the loop (10 minutes apart)", "int", 8, min=2, max=13),
    ],
    # The Web page card.
    "web": [
        f("pin", "Password (blank = no password)", "secret", max=100),
        f("port", "Port", "int", 8080, min=1, max=65535,
          help="After a restart the page moves to this port, so its address changes too."),
        f("enabled", "Web page on", "bool", True,
          help="Off: after the next restart this page is gone until enabled = true is put back in "
               "config.toml over SSH."),
    ],
    # The Wi-Fi card.
    "wifi": [
        f("setup_network", "Start the LED-Matrix-Setup network when no saved Wi-Fi is in reach", "bool", True,
          help="Off: when the ticker can't join a network, it just keeps trying. Wi-Fi can then only be "
               "changed over SSH."),
    ],
    # On the Display card (brightness is on the Brightness card).
    "hardware": [
        f("hardware_mapping", "Adapter board", "select", "adafruit-hat",
          options=["adafruit-hat", "adafruit-hat-pwm", "regular", "regular-pi1", "classic",
                   "classic-pi1", "compute-module"],
          labels={"adafruit-hat": "Adafruit Bonnet / HAT",
                  "adafruit-hat-pwm": "Adafruit Bonnet / HAT with the PWM mod",
                  "regular": "SEENGREAT adapter, or wired straight to the Pi (regular)"}),
        f("panel_type", "Panel chip", "select", "", options=["", "FM6126A", "FM6127"],
          labels={"": "Standard (most panels)", "FM6126A": "FM6126A (try this if the panels stay dark)"}),
        f("gpio_slowdown", "GPIO slowdown (raise if pixels sparkle or look garbled; Pi 3: 1–2, Pi 4: 3–4)",
          "int", 2, min=0, max=5),
    ],
}

SCREENS: dict[str, dict] = {
    "text": {"title": "Text", "section": "text"},
    "worldmap": {"title": "World map", "section": "worldmap",
                 "note": "Day and night across the world."},
    "bible": {"title": "Bible verse", "section": "bible", "note": "The Bible App's verse of the day."},
    "clocks": {"title": "World clocks", "section": "clocks"},
    "daily": {"title": "Daily learning", "section": "daily",
              "note": "Word of the day (Merriam-Webster), a quote, a flag, history and sports history "
                      "(Wikipedia), trivia (Open Trivia DB) and a phrase to learn."},
    "launches": {"title": "Space launches", "section": "launches",
                 "note": "Upcoming launches with a live countdown (Launch Library 2)."},
    "updates": {"title": "Software updates", "section": "updates",
                "note": "What changed lately (pushed to GitHub) and whether this device has it yet: INSTALLS "
                        "TONIGHT, then INSTALLED. Hidden when nothing changed in the last few days."},
    "radar": {"title": "Weather radar", "section": "radar",
              "note": "Rain and snow over the last hour or so around the first weather city (RainViewer, CARTO)."},
    "gainers": {"title": "Top gainers", "section": "movers", "note": "Today's biggest US stock gains (Yahoo Finance)."},
    "losers": {"title": "Top losers", "section": "movers", "note": "Today's biggest US stock drops (Yahoo Finance)."},
    "most-active": {"title": "Most active stocks", "section": "movers", "note": "Today's most traded US stocks."},
    "market-cap": {"title": "Biggest companies", "section": "movers", "note": "The largest US companies by market value."},
    "crypto": {"title": "Crypto", "section": "crypto", "note": "Prices, 24-hour change and 7-day charts (CoinGecko)."},
    # In Add screen, these two go first under Pixel art (group, first).
    "pixelart": {"title": "Pixel art mix", "section": "pixelart", "group": "art", "first": 0,
                 "add_label": "Pixel art mix: all of them, taking turns",
                 "note": "Takes turns through the animations you tick; the ticker stops while one plays. Each "
                         "is also a screen of its own (Add screen › Pixel art), with its own settings: the "
                         "weather it shows, the time of day, the stadium's colors. For short ones between "
                         "the other screens, add Pixel art between screens."},
    "breaks": {"title": "Pixel art between screens", "section": "breaks", "group": "art", "first": 1,
               "note": "A short pixel-art scene between the other screens, a different one each time: tick "
                       "the ones it picks from. Set its days and times under When it shows (for example "
                       "weekend mornings). The weather scenes use the look set on their own screens."},
    "race": {"title": "Horse race", "section": "race",
             "note": "Pick a color before the start; a random winner every time. Start one now from the Play page."},
    "pet": {"title": "Dog", "section": "pet",
            "note": "Comes by between screens and does a trick: ball, frisbee, squirrel, a snack at "
                    "mealtimes, the newspaper in the morning, asleep at night. Pick its next trick on the "
                    "Play page (🎮 at the top). Set its days and times under When it shows."},
    "train": {"title": "Train", "section": "train",
              "note": "A little steam train that rolls through between screens."},
    "status": {"title": "Device status",
               "note": "Web page address, internet, CPU, memory, disk, and any screen whose data is failing."},
    "weather": {"title": "Weather", "section": "weather", "items": "cities"},
    "traffic": {"title": "Traffic", "section": "traffic", "items": "routes"},
    "calendar": {"title": "Calendar", "section": "calendar",
                 "note": "Google Calendar: Settings > your calendar > Integrate calendar > "
                         "\"Secret address in iCal format\". Treat it like a password."},
    "alerts": {"title": "Severe weather alerts", "section": "alerts",
               "note": "National Weather Service alerts for the first weather city. Hidden when there are none."},
    "spotify": {"title": "Spotify", "section": "spotify",
                "note": "Hidden when nothing is playing. After saving the app's ID and secret, run "
                        "\"python -m ledmatrix.sources.spotify\" once to log in."},
    "steam": {"title": "Steam sales", "section": "steam"},
    "stocks": {"title": "Stocks", "section": "stocks", "note": "Yahoo Finance, delayed up to 15 minutes."},
    "packers": {"title": "Packers", "note": "Last game, next game, standings and injuries."},
    "packers-news": {"title": "Packers news", "section": "news", "note": "Hidden when there's nothing new."},
    "playoffs": {"title": "NFC playoffs"},
    "playoffs-afc": {"title": "AFC playoffs"},
    "redzone": {"title": "Red zone", "note": "Live games inside the 20; hidden when there are none."},
    "packers-live": {"title": "Packers live scoreboard", "section": "scoreboard",
                     "note": "An 8-bit stadium scoreboard: score, clock, down and distance, the last play, "
                             "fireworks on a score. Between games it counts down to kickoff."},
    "nfl-scores": {"title": "NFL scores", "section": "nfl_scores", "note": "Every game this week. Hidden when there are none."},
    "basketball": {"title": "Basketball scores", "section": "basketball",
                   "note": "Today's games, one screen per league. Each hides when it has no games."},
    "tennis": {"title": "Tennis scores", "section": "tennis", "note": "Live and recent matches. Hidden when nothing's on."},
    "college": {"title": "College football", "section": "college"},
    "brewers": {"title": "Brewers", "note": "Last game, next game, record and series."},
    **_art_screens(),
}


# -- the page's view ------------------------------------------------------------------

def schema() -> dict:
    """SECTIONS with the icon list filled in, for the page."""
    icons = icon_names()

    def fill(fields):
        out = []
        for fd in fields:
            fd = dict(fd)
            if fd.get("suggest") == "icons":
                fd["suggest"] = icons
            if "item" in fd:
                fd["item"] = fill(fd["item"])
            out.append(fd)
        return out
    return {name: fill(fields) for name, fields in SECTIONS.items()}


def values(cfg: dict) -> dict:
    """Each section's current settings, with defaults for the ones not in config.toml."""
    out = {}
    for name, fields in SECTIONS.items():
        current = cfg.get(name, {})
        out[name] = {fd["key"]: ([dict(i) for i in current.get(fd["key"], []) if isinstance(i, dict)]
                                 if fd["kind"] == "list" else current.get(fd["key"], fd["default"]))
                     for fd in fields if fd["kind"] != "spacer"}
    return out


# -- checking what the page sends -------------------------------------------------------

HEX = re.compile(r"[0-9a-f]{6}")
TICKER = re.compile(r"[A-Z0-9.^=\-]{1,20}")


def _number(value, low: float, high: float, what: str, integer: bool = True):
    try:
        n = int(value) if integer else float(value)
    except (TypeError, ValueError):
        raise Invalid(f"{what} must be a number")
    if not low <= n <= high:
        raise Invalid(f"{what} must be between {low:g} and {high:g}")
    return n


def clean_value(fd: dict, value, where: str):
    what = f"{where}{fd['label']}"
    kind = fd["kind"]
    if kind == "bool":
        return bool(value)
    if kind == "int":
        return _number(value, fd.get("min", 0), fd.get("max", 10**6), what)
    if kind == "select":
        if value not in fd["options"]:
            raise Invalid(f"{what}: pick one of {', '.join(fd['options'])}")
        return value
    if kind == "color":
        text = str(value or "").strip().lstrip("#").lower()
        if not HEX.fullmatch(text):
            raise Invalid(f"{what}: use a color like 00c8ff")
        return text
    if kind == "map":
        return _clean_map(fd, value, what)
    if kind == "lines":
        items = value if isinstance(value, list) else str(value or "").splitlines()
        lines = [str(x).strip()[: fd.get("max", 200)] for x in items if str(x).strip()]
        if len(lines) > 30:
            raise Invalid(f"{what}: 30 at most")
        return lines
    if kind == "times":
        return _clean_times(value, what)
    if kind == "tickers":
        items = value if isinstance(value, list) else re.split(r"[\s,]+", str(value or ""))
        tickers = [str(t).strip().upper() for t in items if str(t).strip()]
        bad = [t for t in tickers if not TICKER.fullmatch(t)]
        if bad:
            raise Invalid(f"{what}: {bad[0]!r} isn't a ticker symbol")
        return list(dict.fromkeys(tickers))       # no repeats, order kept
    text = str(value if value is not None else "").strip()[: fd.get("max", 200)]
    if fd.get("required") and not text:
        raise Invalid(f"{what} can't be empty")
    return text


def _clean_times(value, what: str) -> list[dict]:
    """[{days, start, end}] from the page, checked and written the way config.toml has them."""
    if not isinstance(value, list):
        raise Invalid(f"{what}: expected a list of times")
    out = []
    for w in value:
        if not isinstance(w, dict):
            raise Invalid(f"{what}: each time needs days, start and end")
        try:
            start, end = parse_time(w.get("start")), parse_time(w.get("end"))
        except (ValueError, TypeError):
            raise Invalid(f"{what}: use times like 08:00")
        item = {"days": days_value(parse_days(w.get("days")))}
        item["start"] = start.strftime("%H:%M") if start else "00:00"
        item["end"] = end.strftime("%H:%M") if end else "24:00"
        out.append(item)
    return out


def _clean_map(fd: dict, value, what: str) -> dict:
    """{key: value} or [[key, value], ...] from the page -> {key: value}. Blank rows are skipped."""
    pairs = value.items() if isinstance(value, dict) else value
    if not isinstance(pairs, (list, tuple, type({}.items()))):
        raise Invalid(f"{what}: expected a list of pairs")
    out = {}
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise Invalid(f"{what}: expected a list of pairs")
        key = str(pair[0] or "").strip()
        text = str(pair[1] if pair[1] is not None else "").strip()[: fd.get("max", 200)]
        if not key and not text:
            continue
        if fd.get("key_kind") == "ticker":
            key = key.upper()
            if not TICKER.fullmatch(key):
                raise Invalid(f"{what}: {key!r} isn't a ticker symbol")
        if not key:
            raise Invalid(f"{what}: {text!r} needs a {fd.get('key_label', 'key').lower()} too")
        if not text:
            raise Invalid(f"{what}: {key} needs a {fd.get('value_label', 'value').lower()}")
        if key in out:
            raise Invalid(f"{what}: {key} is in the list twice")
        out[key] = text
    return out


def clean_items(fd: dict, items, section: str) -> list[dict]:
    if not isinstance(items, list):
        raise Invalid(f"{section}: expected a list of {fd['label'].lower()}")
    known = {sub["key"] for sub in fd["item"]} | {"latitude", "longitude"}
    out, seen = [], set()
    for n, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise Invalid(f"{section}: {fd['noun']} {n} isn't valid")
        where = f"{fd['noun'].title()} {str(item.get('name') or n)[:30]}: "
        clean = {}
        for sub in fd["item"]:
            if sub["kind"] == "location":
                lat, lon = item.get("latitude"), item.get("longitude")
                if lat in (None, "") or lon in (None, ""):
                    if sub.get("required"):
                        raise Invalid(f"{where}find its location first (search by city or ZIP)")
                    continue
                clean["latitude"] = _number(lat, -90, 90, f"{where}latitude", integer=False)
                clean["longitude"] = _number(lon, -180, 180, f"{where}longitude", integer=False)
                continue
            value = clean_value(sub, item.get(sub["key"], sub["default"]), where)
            if sub.get("unique"):
                if value.lower() in seen:
                    raise Invalid(f"two {fd['label'].lower()} are named {value!r}: names must be different")
                seen.add(value.lower())
            clean[sub["key"]] = value
        # Keep anything else the item had (settings the page doesn't show).
        for k, v in item.items():
            if k not in known and not k.startswith("_") and isinstance(v, (str, int, float, bool)):
                clean[k] = v
        out.append(clean)
    return out


def clean_section(name: str, sent) -> dict:
    """What the page sent for one section -> the checked values, for the keys it sent."""
    if name not in SECTIONS:
        raise Invalid(f"unknown settings section {name!r}")
    if not isinstance(sent, dict):
        raise Invalid(f"{name}: expected an object")
    out = {}
    for fd in SECTIONS[name]:
        if fd["key"] not in sent or fd["kind"] == "spacer":
            continue
        value = sent[fd["key"]]
        out[fd["key"]] = clean_items(fd, value, name) if fd["kind"] == "list" else clean_value(fd, value, "")
    return out


def is_list(section: str, key: str) -> bool:
    return any(fd["key"] == key and fd["kind"] == "list" for fd in SECTIONS.get(section, []))


def is_times(section: str, key: str) -> bool:
    return any(fd["key"] == key and fd["kind"] == "times" for fd in SECTIONS.get(section, []))


def is_map(section: str, key: str) -> bool:
    return any(fd["key"] == key and fd["kind"] == "map" for fd in SECTIONS.get(section, []))
