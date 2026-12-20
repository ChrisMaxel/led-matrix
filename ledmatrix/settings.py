"""Panel settings, the screen list, the dim schedule, and saving changes to config.toml.

Changes are written with tomlkit, so the comments in config.toml are kept. Every
save is checked first (a broken file is never written) and written in one step.
"""

from __future__ import annotations

import os
import threading
import tomllib
from datetime import datetime
from typing import Callable

from .config import CONFIG_PATH
from .schedule import Window, parse_days, parse_time

DISPLAY_DEFAULTS = {
    "display": "terminal",       # "terminal" (simulator) or "rgbmatrix" (real panels)
    "terminal_style": "block",   # simulator look: "block" or "led"
    "panels": 2,                 # 64x32 panels chained side by side
    "fps": 60,
    "speed": 25,                 # default scroll speed, pixels/second
    "gap": 32,                   # blank pixels between screens
    "boot_screen": True,         # show the LED MATRIX logo and a loading bar at start-up
    # Older config files dim with these three instead of dim_schedule (see dim_schedule()).
    "night_start": "",
    "night_end": "",
    "night_brightness": 20,
}

DISPLAY_DIM_KEYS = ("dim_schedule", "night_start", "night_end", "night_brightness")

WEB_DEFAULTS = {"enabled": True, "port": 8080, "pin": ""}

# On a Raspberry Pi: start the LED-Matrix-Setup network when no saved Wi-Fi is in reach.
WIFI_DEFAULTS = {"setup_network": True}

# Settings that only take effect after a restart.
RESTART_KEYS = ("display", "terminal_style", "panels", "fps")
HARDWARE_RESTART_KEYS = ("hardware_mapping", "panel_type", "gpio_slowdown")
WEB_RESTART_KEYS = ("enabled", "port")


def restart_values(cfg: dict) -> dict:
    """The settings the running app started with that it can't change on the fly."""
    d, hw, w = display_settings(cfg), cfg.get("hardware", {}), web_settings(cfg)
    return {**{k: d[k] for k in RESTART_KEYS},
            **{f"hardware.{k}": hw.get(k) for k in HARDWARE_RESTART_KEYS},
            **{f"web.{k}": w[k] for k in WEB_RESTART_KEYS}}


def screens_key(cfg: dict) -> dict:
    """Everything the screens are built from. When a change leaves this the same (only
    brightness, the dim schedule, the web page or Wi-Fi changed), the screens keep running
    instead of being rebuilt, so the panel doesn't blink and nothing is downloaded again."""
    key = {k: v for k, v in cfg.items() if k not in ("hardware", "web", "wifi")}
    key["display"] = {k: v for k, v in cfg.get("display", {}).items()
                      if k not in DISPLAY_DIM_KEYS and k != "boot_screen"}
    return key


def display_settings(cfg: dict) -> dict:
    return {**DISPLAY_DEFAULTS, **cfg.get("display", {})}


def web_settings(cfg: dict) -> dict:
    return {**WEB_DEFAULTS, **cfg.get("web", {})}


def wifi_settings(cfg: dict) -> dict:
    return {**WIFI_DEFAULTS, **cfg.get("wifi", {})}


def screen_entries(cfg: dict) -> list[dict]:
    """The [[screens]] list: name, enabled, days, start, end, speed."""
    return [dict(e) for e in cfg.get("screens", []) if e.get("name")]


def day_brightness(cfg: dict) -> int:
    return int(cfg.get("hardware", {}).get("brightness", 70))


# -- dimming ------------------------------------------------------------------------

def dim_schedule(cfg: dict) -> list[dict]:
    """The times the panel dims or turns off: [{days, start, end, brightness}], where
    brightness is 1-100 or 0 = off. Under [display] in config.toml:

        dim_schedule = [
          { days = "daily", start = "23:00", end = "06:00", brightness = 0 },
        ]

    Older config files have one night_start / night_end / night_brightness instead."""
    d = cfg.get("display", {})
    if "dim_schedule" in d:
        return [dict(w) for w in d.get("dim_schedule") or [] if isinstance(w, dict)]
    if d.get("night_start") and d.get("night_end"):
        return [{"days": "daily", "start": d["night_start"], "end": d["night_end"],
                 "brightness": d.get("night_brightness", 20)}]
    return []


def _window(w: dict) -> Window:
    return Window(parse_days(w.get("days")), parse_time(w.get("start")), parse_time(w.get("end")))


def scheduled_brightness(cfg: dict, now: datetime | None = None) -> int | None:
    """The brightness a dim time sets right now (the darkest, if several are on), or
    None outside them all."""
    now = now or datetime.now()
    levels = []
    for w in dim_schedule(cfg):
        try:
            if _window(w).active(now):
                levels.append(max(0, min(100, int(w.get("brightness", 0)))))
        except (ValueError, TypeError):        # a time or level that can't be read: skip it
            continue
    return min(levels) if levels else None


def dim_factor(cfg: dict, now: datetime | None = None) -> float:
    """How much of the normal brightness to show right now: 1.0 outside the dim times,
    less inside one, 0 = panel off. A dim time never makes the panel brighter."""
    level = scheduled_brightness(cfg, now)
    if level is None:
        return 1.0
    return min(1.0, max(0.0, level / max(1, day_brightness(cfg))))


# -- fun-only times (Pixel art settings) ----------------------------------------------

def fun_times(cfg: dict) -> list[dict]:
    """When only the fun screens show (pixel art, the pet, the race): [{days, start, end}]
    from [pixelart] fun_times."""
    return [dict(w) for w in cfg.get("pixelart", {}).get("fun_times") or [] if isinstance(w, dict)]


def fun_time_now(cfg: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now()
    for w in fun_times(cfg):
        try:
            if _window(w).active(now):
                return True
        except (ValueError, TypeError):
            continue
    return False


# -- saving -----------------------------------------------------------------------

def _write(text: str) -> None:
    text = text.replace("\r\n", "\n")   # write_text adds Windows line endings itself
    tomllib.loads(text)  # raises if it isn't valid TOML: nothing is written
    tmp = CONFIG_PATH.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def save_text(text: str) -> None:
    """Replace config.toml with this text (after checking it's valid)."""
    with _editing:
        _write(text)


_editing = threading.Lock()   # one change at a time (the brightness slider sends several)


def edit(change: Callable) -> None:
    """Load config.toml, let change(doc) modify it, save it with comments kept."""
    import tomlkit

    with _editing:
        doc = tomlkit.parse(CONFIG_PATH.read_text(encoding="utf-8"))
        change(doc)
        _write(tomlkit.dumps(doc))


def put(table, key: str, value) -> None:
    """table[key] = value. A new key goes right after the table's last setting: tomlkit
    on its own adds it after the comments at the end of the table, which are usually the
    heading of the next section."""
    if key in table:
        table[key] = value
        return
    from tomlkit.items import AoT, Table

    container = getattr(table, "value", None)
    body = getattr(container, "body", None)
    if body:
        last = -1
        for i, (k, item) in enumerate(body):
            if k is not None and not isinstance(item, (Table, AoT)):   # a key = value line
                last = i
        try:
            container._insert_at(last + 1, key, value)
            dict.__setitem__(table, key, container[key])
            return
        except (ValueError, AttributeError, TypeError):   # it goes at the very end anyway
            pass
    table[key] = value


def put_map(parent, key: str, mapping: dict) -> None:
    """parent[key] = mapping, written as its own [parent.key] table. An existing table is
    changed in place, so the comments in it stay."""
    if key not in parent:
        if mapping:
            put(parent, key, mapping)
        return
    table = parent[key]
    if not hasattr(table, "value"):
        parent[key] = mapping
        return
    for k in [k for k in table.keys() if k not in mapping]:
        del table[k]
    for k, v in mapping.items():
        if k not in table or not same(table[k], v):
            put(table, k, v)


def inline_list(items: list[dict]):
    """A list of dicts -> a TOML array with one {inline table} per line."""
    import tomlkit

    arr = tomlkit.array()
    for x in items:
        it = tomlkit.inline_table()
        it.update(x)
        arr.append(it)
    return arr.multiline(True)


def table_list(items: list[dict]):
    """A list of dicts -> a TOML array of tables ([[name]] blocks), skipping empty values.
    A list of dicts inside one (a screen's times) is written as one {inline table} per line."""
    import tomlkit

    aot = tomlkit.aot()
    for item in items:
        t = tomlkit.table()
        for k, v in item.items():
            if v is None or v == "" or v == []:
                continue
            if isinstance(v, list) and all(isinstance(x, dict) for x in v):
                v = inline_list(v)
            t[k] = v
        aot.append(t)
    if len(aot):
        aot[-1].add(tomlkit.nl())     # a blank line before whatever section comes next
    return aot


def same(a, b) -> bool:
    """Do two config values hold the same data (tomlkit items vs. plain values)?"""
    unwrap = lambda v: v.unwrap() if hasattr(v, "unwrap") else v
    return unwrap(a) == unwrap(b)


def section(doc, name: str):
    """doc[name], creating the [name] table if it's missing."""
    import tomlkit

    if name not in doc:
        doc[name] = tomlkit.table()
    return doc[name]
