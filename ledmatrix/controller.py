"""Runs everything: shows the start-up screen, builds the screens from config.toml,
reloads them when the file changes (from the web page or an editor), applies the
brightness and dim schedule, and serves the web page."""

from __future__ import annotations

import importlib.util
import os
import sys
import time

from . import config, settings, wifi
from .alerts import Alert
from .app import App
from .boot import BootSplash
from .displays import create_display
from .schedule import Schedule
from .screens import registry
from .screens.base import Screen
from .screens.general.status import StatusScreen
from .screens.general.text import TextScreen
from .screens.general.wifi_setup import WifiSetupScreen

PANEL_WIDTH, PANEL_HEIGHT = 64, 32

BOOT_MIN_DIM = 0.3        # the start-up screen and Wi-Fi setup steps never show fully dark
BOOT_WIFI_WAIT = 100.0    # most seconds the start-up screen waits for Wi-Fi
BOOT_DATA_WAIT = 20.0     # ... and then for the screens' first data


def _mtime() -> float:
    try:
        return config.CONFIG_PATH.stat().st_mtime
    except OSError:
        return 0.0


def make_display(kind: str, d: dict, cfg: dict):
    width, height = PANEL_WIDTH * int(d["panels"]), PANEL_HEIGHT
    note = ""
    if kind == "rgbmatrix" and importlib.util.find_spec("rgbmatrix") is None:
        kind, note = "terminal", "rgbmatrix not installed - showing simulator"
    if kind == "terminal":
        return create_display("terminal", width, height, style=d["terminal_style"], note=note)
    hw = cfg.get("hardware", {})
    return create_display(
        "rgbmatrix", width, height,
        chain_length=int(d["panels"]),
        hardware_mapping=hw.get("hardware_mapping", "adafruit-hat"),
        panel_type=hw.get("panel_type", ""),
        brightness=hw.get("brightness", 70),
        gpio_slowdown=hw.get("gpio_slowdown", 2),
    )


def _title(screen: Screen) -> str:
    """'convenience/weather:naples' -> 'WEATHER', for the start-up screen's tiny font."""
    from .web.fields import SCREENS

    short = (screen.entry or type(screen).__name__).rpartition("/")[2].partition(":")[0]
    title = SCREENS.get(short, {}).get("title", short)
    return title.partition(" (")[0].upper()


class Controller:
    def __init__(self, screens_override: list[str] | None = None, display_override: str | None = None,
                 web: bool = True):
        self.cfg = config.load()
        self._mtime = _mtime()
        self.boot_started = time.monotonic()
        self.online_at: float | None = None     # when the network was first up (start-up screen)
        self.pin = str(settings.web_settings(self.cfg)["pin"] or "")   # the web page's password
        self.screens_override = screens_override
        d = settings.display_settings(self.cfg)
        self.started_with = settings.restart_values(self.cfg)
        self.display = make_display(display_override or d["display"], d, self.cfg)
        self.build_errors: list[str] = []
        self.config_error = ""
        self.restart_requested = False
        self.web_url = ""
        self.web_port = int(settings.web_settings(self.cfg)["port"])
        self.web_error = ""
        if web and settings.web_settings(self.cfg)["enabled"]:
            self._start_web()
        self.app = App(self.display, self.build_screens(), d["fps"], d["speed"], d["gap"])
        # On a Raspberry Pi: watch the Wi-Fi and run the setup network when it can't connect.
        self.wifi_mode: str | None = None
        self.wifi_watching = wifi.supported() and bool(settings.wifi_settings(self.cfg)["setup_network"])
        if self.wifi_watching:
            wifi.start_watcher()
        else:
            self.online_at = self.boot_started
        self.splash: BootSplash | None = None
        if d["boot_screen"]:
            self.splash = BootSplash(self.display.width, self.display.height)
            self.app.overlay = self.splash
        self.apply_brightness()

    # -- screens -----------------------------------------------------------

    def entries(self) -> list[dict]:
        if self.screens_override:
            return [{"name": n} for n in self.screens_override]
        return [e for e in settings.screen_entries(self.cfg) if e.get("enabled", True)]

    def build_screens(self) -> list[Screen]:
        screens: list[Screen] = []
        self.build_errors = []
        for entry in self.entries():
            try:
                made = registry.build(entry["name"], self.cfg)
            except Exception as exc:          # unknown name, missing setting...
                self.build_errors.append(f"{entry['name']}: {exc}")
                continue
            schedule = Schedule.from_config(entry)
            several = len([m for m in made if m.refresh_interval > 0]) > 1   # e.g. every weather city
            for s in made:
                s.entry = entry["name"]
                if several and ":" not in entry["name"] and getattr(s, "name", ""):
                    s.entry += ":" + str(s.name).lower()       # "convenience/weather:naples"
                s.schedule = None if schedule.always else schedule
                if entry.get("speed"):
                    s.speed = float(entry["speed"])
                if isinstance(s, StatusScreen):
                    s.web_url = self.web_url
            screens += made
        if not screens:
            hint = f"OPEN {self.web_url} TO PICK SCREENS" if self.web_url else "TURN ON A SCREEN IN CONFIG.TOML"
            screens = [TextScreen(f"NO SCREENS ON - {hint}", (150, 150, 150))]
        return screens

    # -- live changes ------------------------------------------------------

    @property
    def restart_needed(self) -> bool:
        return settings.restart_values(self.cfg) != self.started_with

    def reload(self) -> None:
        """config.toml changed: rebuild the screens with the new settings."""
        old = self.cfg
        try:
            self.cfg = config.load()
            self.config_error = ""
        except Exception as exc:              # a typo in config.toml: keep running as is
            self.config_error = str(exc)
            return
        self.pin = str(settings.web_settings(self.cfg)["pin"] or "")
        if self.wifi_mode == "setup":         # the setup instructions stay until Wi-Fi works
            return
        if settings.screens_key(self.cfg) == settings.screens_key(old):
            return                            # only brightness, dimming, web or Wi-Fi settings changed
        d = settings.display_settings(self.cfg)
        self.app.set_screens(self.build_screens(), d["speed"], d["gap"])

    def on_second(self) -> None:
        mtime = _mtime()
        if mtime != self._mtime:
            self._mtime = mtime
            self.reload()
        self.check_wifi()
        self.update_boot()
        self.apply_brightness()

    def apply_brightness(self) -> None:
        """The brightness setting, lowered (or off) during a dim time."""
        if hasattr(self.display, "brightness"):   # LED panels: a new brightness applies right away
            self.display.brightness = settings.day_brightness(self.cfg)
        factor = settings.dim_factor(self.cfg)
        if self.app.overlay is not None or self.wifi_mode == "setup":
            factor = max(factor, BOOT_MIN_DIM)    # someone just plugged it in: let them see it
        self.display.set_dim(factor)

    # -- start-up screen ---------------------------------------------------------

    def update_boot(self) -> None:
        """Move the start-up screen's bar along: Wi-Fi first (on the Pi), then each
        screen's first data. It ends when everything has loaded, or after a while anyway."""
        sp = self.splash
        if sp is None or sp.done:
            return
        if self.app.overlay is not sp:        # it already finished
            self.splash = None
            return
        now = time.monotonic()
        waited = now - self.boot_started
        if self.wifi_watching and self.wifi_mode not in ("connected", "wired"):
            if self.wifi_mode == "setup":
                sp.abort()                    # the Wi-Fi setup steps take over the panel
            elif waited >= BOOT_WIFI_WAIT:
                sp.finish()
            else:
                text = "CONNECTING TO WI-FI..." if waited < 20 else "STILL LOOKING FOR WI-FI..."
                sp.set_progress(0.4 * min(1.0, waited / 60), text)
            return
        if self.online_at is None:
            self.online_at = now
        base = 0.4 if self.wifi_watching else 0.0
        data = [s for s in self.app.screens if s.refresh_interval > 0 and s.active()]
        waiting = [s for s in data if s.last_update is None and (s.last_try or 0) < self.online_at]
        if not waiting or now - self.online_at >= BOOT_DATA_WAIT:
            if self.web_url and not self.web_url.startswith("http://127."):
                sp.set_progress(1.0, f"SETTINGS  {self.web_url.upper()}", highlight=True)
                sp.finish(hold=3.0)
            else:
                sp.set_progress(1.0, "READY")
                sp.finish()
            return
        sp.set_progress(base + (1 - base) * (len(data) - len(waiting)) / len(data),
                        f"LOADING {_title(waiting[0])}...")

    # -- Wi-Fi -------------------------------------------------------------

    def check_wifi(self) -> None:
        """Swap the setup instructions in or out as the Pi loses or finds a network."""
        mode = wifi.mode()
        if mode == self.wifi_mode:
            return
        before, self.wifi_mode = self.wifi_mode, mode
        online = mode in ("connected", "wired")
        if online:
            self._refresh_web_url()
            if before not in ("connected", "wired"):
                self.app.network_epoch += 1   # screens whose data failed offline: try again now
        d = settings.display_settings(self.cfg)
        if mode == "setup":
            self.app.set_screens([WifiSetupScreen(self.web_port, self.display.width)], d["speed"], d["gap"])
        elif before == "setup":
            self.app.set_screens(self.build_screens(), d["speed"], d["gap"])
            if online and self.web_url:
                self.app.ticker.show_alert(Alert("WI-FI CONNECTED", self.web_url.removeprefix("http://"),
                                                 ((0, 110, 50), (0, 35, 15)), seconds=10.0))

    def _refresh_web_url(self) -> None:
        """The Pi's address changes with the network (or arrives late after booting)."""
        if not self.web_url:
            return
        from .health import local_ip

        url = f"http://{local_ip()}:{self.web_port}"
        if url != self.web_url:
            self.web_url = url
            for s in self.app.screens:
                if isinstance(s, StatusScreen):
                    s.web_url = url

    def test_alert(self) -> None:
        self.app.ticker.show_alert(Alert("TEST ALERT", "THE PANEL CAN FLASH ALERTS",
                                         ((0, 90, 200), (0, 25, 60)), seconds=5.0))

    def request_restart(self) -> None:
        self.restart_requested = True
        self.app.stop()

    # -- web page ----------------------------------------------------------

    def _start_web(self) -> None:
        from .health import local_ip
        from .web.server import start

        w = settings.web_settings(self.cfg)
        try:
            start(self, self.web_port)
            self.web_url = f"http://{local_ip()}:{w['port']}"
            note = f"web page: http://localhost:{w['port']}"
        except OSError as exc:                # e.g. the port is already in use
            self.web_error = str(exc)
            note = f"web page off: port {w['port']} is in use (is the app already running?)"
        if hasattr(self.display, "note"):     # simulator: show it under the panel
            self.display.note = " | ".join(n for n in (self.display.note, note) if n)

    # -- run ---------------------------------------------------------------

    def run(self, seconds: float | None = None) -> None:
        self.app.run(seconds, self.on_second)
        if self.restart_requested:
            time.sleep(0.5)                   # let the web page get its answer first
            os.execv(sys.executable, [sys.executable, *sys.argv])
