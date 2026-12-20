"""Each screen's own settings, as the web page shows them under that screen, and the
checks on what the page sends back before it goes into config.toml.

SECTIONS: config.toml section -> its fields. SCREENS: screen -> its title, the section
it reads, and a note. To put a new setting on the page, add a field here.
"""

from __future__ import annotations

import re

from ..icons import MONO_ICONS
from ..logos import ASSET_DIR, MY_ICON_DIR


class Invalid(ValueError):
    """What the page sent can't be saved (the message says why)."""


def f(key: str, label: str, kind: str = "text", default=None, **extra) -> dict:
    """kind: text, secret (hidden while typing), int, bool, select, color, tickers,
    location (latitude + longitude, found by city or ZIP), list (one form per item),
    map (rows of key = value, e.g. a ticker and the name to show for it)."""
    if default is None:
        default = {"bool": False, "int": 0, "list": [], "tickers": [], "map": {}}.get(kind, "")
    return {"key": key, "label": label, "kind": kind, "default": default, **extra}


ICON_HELP = ("A built-in icon (car, house, briefcase...), a PNG in assets/icons or assets/my-icons, any word "
             "to find an emoji (pizza; ◀ ▶ step through the matches), or site:company.com for a website's icon.")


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
        f("api_key", "TomTom API key (blank = simulated drive times)", "secret", max=200, shared=True),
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
    "printer": [
        f("name", "Name on the panel", default="A1", max=20),
        f("host", "Printer IP address", max=100),
        f("serial", "Serial number", max=40),
        f("access_code", "Access code", "secret", max=40),
        f("show_finished_minutes", "Keep showing a finished print for (minutes)", "int", 30, min=0, max=1440),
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
    "status": {"title": "Device status",
               "note": "Web page address, internet, CPU, memory, disk, and any screen whose data is failing."},
    "weather": {"title": "Weather", "section": "weather", "items": "cities"},
    "traffic": {"title": "Traffic", "section": "traffic", "items": "routes"},
    "calendar": {"title": "Calendar", "section": "calendar",
                 "note": "Google Calendar: Settings > your calendar > Integrate calendar > "
                         "\"Secret address in iCal format\". Treat it like a password."},
    "printer": {"title": "3D printer", "section": "printer",
                "note": "Bambu Lab, shown while printing. On the printer: Settings > LAN Only Mode on, "
                        "then Developer Mode on; the IP and access code are on that screen."},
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
    "redzone-sim": {"title": "Red zone (simulated)", "note": "Always a made-up drive, for testing the look."},
    "college": {"title": "College football", "section": "college"},
    "brewers": {"title": "Brewers", "note": "Last game, next game, record and series."},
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
                     for fd in fields}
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
        if fd["key"] not in sent:
            continue
        value = sent[fd["key"]]
        out[fd["key"]] = clean_items(fd, value, name) if fd["kind"] == "list" else clean_value(fd, value, "")
    return out


def is_list(section: str, key: str) -> bool:
    return any(fd["key"] == key and fd["kind"] == "list" for fd in SECTIONS.get(section, []))


def is_map(section: str, key: str) -> bool:
    return any(fd["key"] == key and fd["kind"] == "map" for fd in SECTIONS.get(section, []))
