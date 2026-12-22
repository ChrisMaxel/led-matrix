"""The settings web page: http://<this device>:8080 from a phone or computer at home.

Only devices on the same network can use it (private and local addresses). Changes
are written to config.toml, which the app picks up within a second. Optional
password: set `pin` under [web] in config.toml (any text, not just digits).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
import socket
import sys
import threading
import tomllib
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING

from .. import config, health, settings, wifi
from ..schedule import DAY_NAMES, days_value, entry_windows, parse_days, parse_time, windows_config
from ..screens import registry
from ..sources import geocode
from . import fields

if TYPE_CHECKING:
    from ..controller import Controller

PAGE = Path(__file__).with_name("index.html")
PLAY_PAGE = Path(__file__).with_name("play.html")
# Tailscale (and similar private VPNs) give each device a 100.64.x.x-100.127.x.x address:
# reaching the page that way means you're on your own private network from anywhere.
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
MAX_BODY = 512 * 1024
SETUP_NETWORK = ipaddress.ip_network(f"{wifi.SETUP_ADDRESS}/24", strict=False)


def _ip(address: str):
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def on_home_network(address: str, local: str = "") -> bool:
    """`address` is the visitor's IP, `local` the IP of this device they reached."""
    ip = _ip(address)
    if ip is None:
        return False
    if ip.is_private or ip.is_loopback or ip.is_link_local:
        return True
    if ip.version == 4 and ip in TAILSCALE:
        return True
    # Home IPv6 gives every device a public address. Devices on the same network
    # share the first 64 bits, so a phone that reached ledticker.local over IPv6
    # matches this device's own address there.
    here = _ip(local)
    if ip.version == 6 and here is not None and here.version == 6:
        return ip in ipaddress.ip_network(f"{here}/64", strict=False)
    return False


class BadRequest(Exception):
    pass


# -- reading the settings for the page ---------------------------------------------

def icon_preview(name: str) -> dict:
    """What an icon name shows on the panel, for the page: a PNG, what it is, and for
    online icons which match it is out of how many (the page's next/previous buttons)."""
    from .. import logos
    from ..canvas import Canvas
    from ..icons import MONO_ICONS, draw_mono_icon
    from ..sources import iconsearch

    name = name.strip()
    out = {"ok": False, "png": "", "label": "", "index": 0, "count": 0}
    if not name:
        return out
    if not logos.available():
        out["label"] = "Previews need Pillow (pip install pillow)"
        return out
    if name in MONO_ICONS:
        canvas = Canvas(24, 24)
        draw_mono_icon(canvas, name, 0, 0, (235, 235, 235), scale=2)
        pixels = [[c if c != (0, 0, 0) else None for c in row] for row in canvas.pixels]
        out["label"] = "built-in icon (drawn in the route's color)"
    else:
        local = logos.local_icon(name)
        pixels = logos.custom_logo(name)
        if local is not None:
            out["label"] = f"your picture: {local.name}"
        else:
            try:
                out["label"], out["index"], out["count"] = iconsearch.describe(name)
            except Exception as exc:          # no match, or offline
                out["label"] = str(exc).replace("'", "")
                return out
    if pixels:
        out["ok"] = True
        out["png"] = "data:image/png;base64," + base64.b64encode(logos.pixels_png(pixels)).decode()
    elif not out["label"].startswith("your"):
        out["label"] += " (couldn't download it right now)"
    return out


_logo: list[bytes | None] = []


def logo_png() -> bytes | None:
    """The chip logo for the page's icon, drawn once."""
    if not _logo:
        from ..logo import png
        _logo.append(png(8))
    return _logo[0]


def read_config() -> tuple[str, str]:
    """(config.toml's text, its version). The version changes whenever the file does."""
    raw = config.CONFIG_PATH.read_bytes()
    return raw.decode("utf-8-sig").replace("\r\n", "\n"), hashlib.sha1(raw).hexdigest()[:16]


def _speed_key(name: str, speeds: dict) -> str | None:
    """The [speeds] key that sets this screen's speed, if any (the same lookup as
    registry.build: "traffic:work" first, then "traffic")."""
    base, _, arg = name.strip().lower().partition(":")
    short = base.rpartition("/")[2]
    for key in ([f"{short}:{arg}"] if arg else []) + [short]:
        if key in speeds:
            return key
    return None


def _speeds(cfg: dict) -> dict:
    return {str(k).lower().rpartition("/")[2]: v for k, v in cfg.get("speeds", {}).items()}


def _page_entry(entry: dict, speeds: dict) -> dict:
    try:
        times = entry_windows(entry)
    except (ValueError, TypeError):           # a time the page can't read: show it as always
        times = []
    # A speed from the older [speeds] table shows on the screen itself; saving the screens
    # moves it there.
    key = _speed_key(entry["name"], speeds)
    speed = entry.get("speed") or (speeds[key] if key else "")
    return {"name": entry["name"], "enabled": entry.get("enabled", True), "speed": speed, "times": times}


def _page_dim(cfg: dict) -> list[dict]:
    """The dim times as the page edits them: [{days, start, end, brightness}]."""
    out = []
    for w in settings.dim_schedule(cfg):
        try:
            start, end = parse_time(w.get("start")), parse_time(w.get("end"))
            out.append({"days": days_value(parse_days(w.get("days"))),
                        "start": start.strftime("%H:%M") if start else "",
                        "end": end.strftime("%H:%M") if end else "",
                        "brightness": max(0, min(100, int(w.get("brightness", 0))))})
        except (ValueError, TypeError, AttributeError):
            continue
    return out


def state(ctl: "Controller") -> dict:
    # Straight from the file, so the page shows what's saved even before the app reloads.
    text, version = read_config()
    try:
        cfg, file_error = tomllib.loads(text), ""
    except tomllib.TOMLDecodeError as exc:
        cfg, file_error = ctl.cfg, str(exc)
    d = {k: v for k, v in settings.display_settings(cfg).items() if k not in settings.DISPLAY_DIM_KEYS}
    speeds = _speeds(cfg)
    return {
        "version": version,
        "display": {**d, "brightness": settings.day_brightness(cfg), "dim_schedule": _page_dim(cfg)},
        "dim_now": settings.scheduled_brightness(cfg),
        "screens": [_page_entry(e, speeds) for e in settings.screen_entries(cfg)],
        "catalog": registry.catalog_names(),
        "screen_info": fields.SCREENS,
        "schema": fields.schema(),
        "sections": fields.values(cfg),
        "speeds": speeds,
        "status": health.snapshot(ctl.app, ctl.web_url),
        "restart_needed": ctl.restart_needed,
        "config_error": file_error or ctl.config_error,
        "build_errors": ctl.build_errors,
        "pin_set": bool(settings.web_settings(cfg)["pin"]),
    }


# -- checking what the page sends ----------------------------------------------------

def _text(value, limit: int = 200) -> str:
    return str(value or "").strip()[:limit]


def _number(value, low: float, high: float, name: str):
    try:
        return fields._number(value, low, high, name)
    except fields.Invalid as exc:
        raise BadRequest(str(exc))


def _time(value, name: str) -> str:
    if value in (None, ""):
        return ""
    try:
        return parse_time(value).strftime("%H:%M")
    except (ValueError, AttributeError):
        raise BadRequest(f"{name}: use a time like 06:30 or 18:00")


def clean_wifi(body: dict) -> tuple[str, str]:
    """The network name and password from the page's Wi-Fi form."""
    ssid = str(body.get("ssid") or "").strip()
    password = str(body.get("password") or "")
    if not ssid or len(ssid.encode()) > 32:
        raise BadRequest("Wi-Fi network names are 1 to 32 characters")
    if password and not 8 <= len(password) <= 64:
        raise BadRequest("Wi-Fi passwords are 8 to 63 characters")
    if any(ord(c) < 32 for c in ssid + password):
        raise BadRequest("the network name or password has a character Wi-Fi doesn't allow")
    return ssid, password


def _days(value, name: str):
    """'daily' / 'weekdays' / 'weekends' / ['mon', ...] from the page, checked."""
    days = value or "daily"
    if isinstance(days, list):
        days = [d for d in (str(x).lower()[:3] for x in days) if d in DAY_NAMES]
        if not days:
            raise BadRequest(f"{name}: pick at least one day")
    elif days not in ("daily", "weekdays", "weekends"):
        raise BadRequest(f"{name}: days must be daily, weekdays, weekends or a list of days")
    return days


def clean_dim(items) -> list[dict]:
    """The dim times from the page: [{days, start, end, brightness}]."""
    if not isinstance(items, list):
        raise BadRequest("dim times: expected a list")
    out = []
    for n, w in enumerate(items, 1):
        if not isinstance(w, dict):
            raise BadRequest("dim times: each one needs days, start, end and brightness")
        name = f"dim time {n}"
        entry = {"days": days_value(parse_days(_days(w.get("days"), name)))}   # ["sat", "sun"] -> "weekends"
        start, end = _time(w.get("start"), f"{name} start"), _time(w.get("end"), f"{name} end")
        if start:
            entry["start"] = start
        if end:
            entry["end"] = end
        entry["brightness"] = _number(w.get("brightness"), 0, 100, f"{name} brightness")
        out.append(entry)
    return out


def clean_screens(items) -> list[dict]:
    if not isinstance(items, list):
        raise BadRequest("screens: expected a list")
    catalog = registry.catalog_names()
    shorts = {c.rpartition("/")[2] for c in catalog}
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise BadRequest("screens: expected a list of screens")
        name = _text(item.get("name"), 120)
        base, colon, arg = name.partition(":")
        if base.rpartition("/")[2] in registry.RETIRED:
            continue                          # taken out of the app (the 3D printer...): drop it
        if base not in catalog and base not in shorts:
            raise BadRequest(f"unknown screen {name!r}")
        if colon and not arg.strip():
            raise BadRequest(f"{base}: give it a name")
        entry = {"name": name, "enabled": bool(item.get("enabled", True))}
        times = item.get("times") or []
        if not isinstance(times, list):
            raise BadRequest(f"{name}: times must be a list")
        windows = []
        for w in times:
            if not isinstance(w, dict):
                raise BadRequest(f"{name}: each time needs days, start and end")
            days = _days(w.get("days"), name)
            windows.append({"days": days, "start": _time(w.get("start"), f"{name} start"),
                            "end": _time(w.get("end"), f"{name} end")})
        entry.update(windows_config(windows))
        if item.get("speed") not in (None, ""):
            entry["speed"] = _number(item["speed"], 1, 200, f"{name} speed")
        out.append(entry)
    return out


def clean_display(b) -> tuple[dict, int, list[dict]]:
    if not isinstance(b, dict):
        raise BadRequest("display: expected an object")
    # Only what the page sends: the page shows just the speed and the gap, and the rest of
    # [display] (the panels, the simulator, the start-up logo) stays as config.toml has it.
    checks = {
        "display": lambda v: v if v in ("terminal", "rgbmatrix") else "terminal",
        "terminal_style": lambda v: v if v in ("block", "led") else "block",
        "panels": lambda v: _number(v, 1, 16, "panels"),
        "fps": lambda v: _number(v, 10, 120, "fps"),
        "speed": lambda v: _number(v, 1, 200, "speed"),
        "gap": lambda v: _number(v, 0, 256, "gap"),
        "boot_screen": bool,
    }
    values = {k: check(b[k]) for k, check in checks.items() if k in b}
    return values, _number(b.get("brightness"), 1, 100, "brightness"), clean_dim(b.get("dim_schedule") or [])


def _put(table, key: str, value) -> None:
    """table[key] = value, but only if it changed (so the file only changes where you did)."""
    if key in table and settings.same(table[key], value):
        return
    if key not in table and value in ("", [], {}):
        return
    settings.put(table, key, value)


def _put_dim(disp, dim: list[dict]) -> None:
    """The dim times go in [display] as dim_schedule, replacing the older night_* settings."""
    for key in ("night_start", "night_end", "night_brightness"):
        if key in disp:
            del disp[key]
    if not dim:
        if "dim_schedule" in disp:
            del disp["dim_schedule"]
    elif not ("dim_schedule" in disp and settings.same(disp["dim_schedule"], dim)):
        settings.put(disp, "dim_schedule", settings.inline_list(dim))


def _drop_merged_speeds(doc, screens: list[dict]) -> None:
    """The page showed [speeds] values on the screens themselves, and saved them there:
    take them out of [speeds] so a speed cleared on the page goes back to the default."""
    if "speeds" not in doc:
        return
    table = doc["speeds"]
    by_short = {str(k).lower().rpartition("/")[2]: k for k in table.keys()}
    for entry in screens:
        key = _speed_key(entry["name"], by_short)
        if key is not None and by_short[key] in table:
            del table[by_short[key]]
    # An empty [speeds] stays: the comments heading the next section belong to it.


def save(body: dict) -> None:
    """Everything the page changed, written to config.toml in one go."""
    sections = body.get("sections") or {}
    if not isinstance(sections, dict):
        raise BadRequest("sections: expected an object")
    cleaned = {name: fields.clean_section(name, values) for name, values in sections.items()}
    screens = clean_screens(body["screens"]) if "screens" in body else None
    display = clean_display(body["display"]) if "display" in body else None
    brightness = _number(body["brightness"], 1, 100, "brightness") if "brightness" in body else None

    def change(doc):
        if screens is not None:
            if not ("screens" in doc and settings.same(doc["screens"], screens)):
                doc["screens"] = settings.table_list(screens)
            _drop_merged_speeds(doc, screens)
        if display:
            values, level, dim = display
            disp = settings.section(doc, "display")
            for k, v in values.items():
                _put(disp, k, v)
            _put_dim(disp, dim)
            _put(settings.section(doc, "hardware"), "brightness", level)
        if brightness is not None:            # the dimmer slider, on its own
            _put(settings.section(doc, "hardware"), "brightness", brightness)
        for name, vals in cleaned.items():
            sec = settings.section(doc, name)
            for key, value in vals.items():
                if fields.is_map(name, key):
                    settings.put_map(sec, key, value)
                elif fields.is_times(name, key):
                    if value:
                        if not (key in sec and settings.same(sec[key], value)):
                            settings.put(sec, key, settings.inline_list(value))
                    elif key in sec:
                        del sec[key]
                elif not fields.is_list(name, key):
                    _put(sec, key, value)
                elif key in sec and settings.same(sec[key], value):
                    continue
                elif value:
                    sec[key] = settings.table_list(value)
                elif key in sec:
                    del sec[key]
    settings.edit(change)


# -- the Play page: the pet and the race ----------------------------------------------

def play_state(ctl: "Controller") -> dict:
    from ..screens.fun import pet

    from ..screens.fun.pixelart import ANIMATION_KEYS, TITLES

    on = {type(s).__name__ for s in ctl.app.screens}
    return {"pet": pet.summary(ctl.cfg.get("pet", {})), "pet_on": "PetScreen" in on,
            "race_on": "RaceScreen" in on, "train_on": "TrainScreen" in on,
            "race_animal": ctl.cfg.get("race", {}).get("animal", "horses"),
            "animations": [[k, TITLES.get(k, k.title())] for k in ANIMATION_KEYS if k != "gifs"],
            "spotlight": ctl.spotlight_state()}


def pet_action(ctl: "Controller", trick: str) -> dict:
    """Pick the dog's next trick (ball, frisbee, squirrel, treat) and bring it on now."""
    from ..screens.fun import pet

    if trick not in pet.TRICKS:
        raise BadRequest("unknown trick")
    pet.request(trick)
    return {"ok": True, "trick": trick, "shown": ctl.show_screen(pet.PetScreen)}


def train_now(ctl: "Controller") -> dict:
    from ..screens.fun.train import TrainScreen

    return {"ok": True, "shown": ctl.show_screen(TrainScreen)}


def start_race(ctl: "Controller") -> dict:
    from ..screens.fun.race import RaceScreen

    race = next((s for s in ctl.app.screens if isinstance(s, RaceScreen)), None)
    if race is None:
        return {"ok": False, "shown": False}
    race.restart = True
    return {"ok": True, "shown": ctl.show_screen(RaceScreen)}


def _saved(ctl: "Controller") -> None:
    """After a save: the new password counts right away, and the panel catches up on the
    next frame instead of within a second."""
    try:
        ctl.pin = str(settings.web_settings(config.load())["pin"] or "")
    except Exception:
        pass
    ctl.app.wake.set()


# -- the HTTP handler ---------------------------------------------------------------

def make_handler(ctl: "Controller"):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ledmatrix"

        def log_message(self, *args):  # keep the terminal clean
            pass

        # -- responses --
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code: int = 200) -> None:
            self._send(code, json.dumps(data).encode(), "application/json")

        def _error(self, code: int, message: str) -> None:
            self._json({"error": message}, code)

        # -- checks --
        def _allowed(self, api: bool, write: bool) -> bool:
            if not on_home_network(self.client_address[0], self.connection.getsockname()[0]):
                self._error(403, "only devices on the home network can use this page")
                return False
            visitor = _ip(self.client_address[0])
            if visitor is not None and visitor.version == 4 and visitor in SETUP_NETWORK:
                wifi.note_visit()             # someone is setting up Wi-Fi: keep the setup network up
            if api:
                pin = ctl.pin
                sent = self.headers.get("X-Pin", "")
                if pin and not hmac.compare_digest(sent.encode(), pin.encode()):
                    self._error(401, "PIN required")
                    return False
            if write:
                # Changes must come from this page itself, not another website.
                origin = self.headers.get("Origin")
                if origin and urllib.parse.urlparse(origin).netloc != self.headers.get("Host"):
                    self._error(403, "cross-site request refused")
                    return False
                if not self.headers.get("Content-Type", "").startswith("application/json"):
                    self._error(415, "send JSON")
                    return False
            return True

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise BadRequest("too large")
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                raise BadRequest("not valid JSON")
            if not isinstance(data, dict):
                raise BadRequest("expected an object")
            return data

        # -- GET --
        def do_GET(self):  # noqa: N802
            url = urllib.parse.urlparse(self.path)
            if url.path in ("/", "/index.html", "/play"):
                if self._allowed(api=False, write=False):
                    page = PLAY_PAGE if url.path == "/play" else PAGE
                    self._send(200, page.read_bytes(), "text/html; charset=utf-8")
                return
            if url.path in ("/logo.png", "/favicon.ico"):
                if self._allowed(api=False, write=False):
                    png = logo_png()
                    if png:
                        self._send(200, png, "image/png")
                    else:
                        self._error(404, "no logo (Pillow isn't installed)")
                return
            if not url.path.startswith("/api/"):
                self._error(404, "not found")
                return
            if not self._allowed(api=True, write=False):
                return
            try:
                if url.path == "/api/state":
                    self._json(state(ctl))
                elif url.path == "/api/version":
                    self._json({"version": read_config()[1]})
                elif url.path == "/api/frame":
                    frame = ctl.app.frame
                    rgb = bytes(frame.rgb)
                    self._json({"w": frame.width, "h": frame.height, "rgb": base64.b64encode(rgb).decode()})
                elif url.path == "/api/geocode":
                    q = _text(urllib.parse.parse_qs(url.query).get("q", [""])[0], 100)
                    places = geocode.lookup(q) if q else []
                    self._json([{"label": p.label, "name": p.name, "latitude": p.latitude,
                                 "longitude": p.longitude} for p in places])
                elif url.path == "/api/icon":
                    self._json(icon_preview(_text(urllib.parse.parse_qs(url.query).get("name", [""])[0], 120)))
                elif url.path == "/api/config":
                    text, version = read_config()
                    self._json({"text": text, "version": version})
                elif url.path == "/api/wifi":
                    rescan = urllib.parse.parse_qs(url.query).get("scan", [""])[0] == "1"
                    self._json(wifi.overview(rescan))
                elif url.path == "/api/play":
                    self._json(play_state(ctl))
                elif url.path == "/api/log":
                    from .. import crashlog

                    self._json({"text": crashlog.tail(300)})
                else:
                    self._error(404, "not found")
            except Exception as exc:
                self._error(500, str(exc))

        # -- POST --
        def do_POST(self):  # noqa: N802
            path = urllib.parse.urlparse(self.path).path
            if not self._allowed(api=True, write=True):
                return
            try:
                body = self._body()
                if path == "/api/save":
                    save(body)
                    _saved(ctl)
                elif path == "/api/config":
                    # The whole file from the editor. Refuse it if the file changed since the
                    # editor loaded it (saved from VS Code, or from another part of the page).
                    if body.get("version") and body["version"] != read_config()[1]:
                        self._error(409, "config.toml changed since you opened it here. "
                                         "Load the latest version, then make your edit again.")
                        return
                    settings.save_text(str(body.get("text", "")))
                    _saved(ctl)
                elif path == "/api/test-alert":
                    ctl.test_alert()
                elif path == "/api/pet":
                    self._json(pet_action(ctl, str(body.get("action", ""))))
                    return
                elif path == "/api/race":
                    self._json(start_race(ctl))
                    return
                elif path == "/api/train":
                    self._json(train_now(ctl))
                    return
                elif path == "/api/spotlight":
                    minutes = body.get("minutes")
                    try:
                        minutes = float(minutes) if minutes not in (None, "", 0, "0") else None
                    except (TypeError, ValueError):
                        raise BadRequest("minutes must be a number")
                    if minutes is not None and not 1 <= minutes <= 24 * 60:
                        raise BadRequest("between 1 minute and 24 hours")
                    try:
                        self._json(ctl.spotlight(str(body.get("animation", "")), minutes))
                    except ValueError as exc:
                        raise BadRequest(str(exc))
                    return
                elif path == "/api/wifi/connect":
                    ssid, password = clean_wifi(body)
                    wifi.start_join(ssid, password, bool(body.get("hidden")))
                elif path == "/api/wifi/forget":
                    uuid = str(body.get("uuid") or "")
                    if not re.fullmatch(r"[0-9a-fA-F-]{8,64}", uuid):
                        raise BadRequest("unknown network")
                    self._json({"ok": True, "disconnecting": wifi.forget(uuid)})
                    return
                elif path == "/api/restart":
                    self._json({"ok": True})
                    threading.Timer(0.3, ctl.request_restart).start()
                    return
                else:
                    self._error(404, "not found")
                    return
                self._json({"ok": True, "version": read_config()[1]})
            except (BadRequest, fields.Invalid, wifi.WifiError) as exc:
                self._error(400, str(exc))
            except Exception as exc:          # e.g. invalid TOML from the editor
                self._error(400, f"{type(exc).__name__}: {exc}")

    return Handler


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows lets a second program share a port that allows reuse, and then answers from
    # either at random (a page that hangs, or an old copy's page): one copy per port there.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address) -> None:
        # A phone locking or a tab closing mid-answer isn't a problem worth printing
        # (it would scribble over the terminal simulator).
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class _DualStackServer(_Server):
    """Listens on IPv6 and IPv4 at once, so http://localhost works whichever one
    the browser tries first (Windows resolves localhost to IPv6 ::1 first)."""
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def start(ctl: "Controller", port: int = 8080) -> ThreadingHTTPServer:
    try:
        server: ThreadingHTTPServer = _DualStackServer(("::", port), make_handler(ctl))
    except OSError:                    # no IPv6 on this device (or the port is taken: tried again below)
        server = _Server(("0.0.0.0", port), make_handler(ctl))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
