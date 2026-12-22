"""Brings config.toml up to date with config.example.toml after an update. It only
adds what's new in the example, and never changes or removes anything you've set.

    python -m ledmatrix.config_update            # add what's new
    python -m ledmatrix.config_update --check    # only list what it would add

What counts as new:
  - a section (say, a new screen's settings), copied with its comments
  - a setting inside a section you already have
  - a screen in the example's [[screens]] list, added at the end of yours just as the
    example has it. Each screen is offered once: delete it and it stays deleted. The
    screens already offered are listed in config.seen.json, next to config.toml.
    The first time this runs, anything it adds comes in turned off.

It also takes out screens that no longer exist (the 3D printer, the simulated red
zone) and their settings.

Lists you fill in yourself (weather cities, traffic routes, calendars, and screens
for one route or city such as "traffic:work") are left alone. On the Pi this runs
after every update (deploy/update.sh); on Windows, double-click update-config.bat.
"""

from __future__ import annotations

import copy
import json
import sys

from . import config, settings

USER_LISTS = {("weather", "cities"), ("traffic", "routes"), ("calendar", "calendars"), ("clocks", "clocks")}
RETIRED_SECTIONS = ("printer",)        # settings of screens that were taken out
RETIRED = {"printer", "redzone-sim"}   # the screens themselves (also in screens/registry.py)
SEEN_NAME = "config.seen.json"


def _is_table(item) -> bool:
    from tomlkit.items import Table
    from tomlkit.container import OutOfOrderTableProxy

    return isinstance(item, (Table, OutOfOrderTableProxy))


def _is_aot(item) -> bool:
    from tomlkit.items import AoT

    return isinstance(item, AoT)


def _merge_table(mine, example, path: str, changes: list[str]) -> None:
    """Add the example's settings that this table doesn't have yet."""
    for key, item in example.items():
        where = f"{path}.{key}"
        if key in mine:
            if _is_table(item) and _is_table(mine[key]):
                _merge_table(mine[key], item, where, changes)
            continue
        if _is_aot(item) and (path, key) in USER_LISTS:
            continue                          # your cities, routes and calendars are yours
        if path == "display" and key == "dim_schedule" and any(k in mine for k in ("night_start", "night_end")):
            continue                          # the older night_* settings still say when to dim
        value = copy.deepcopy(item)
        if _is_table(value) or _is_aot(value):
            mine[key] = value
        else:
            settings.put(mine, key, value)
        changes.append(f"added {where}")


def _retire(mine, changes: list[str]) -> None:
    """Take out screens that no longer exist, and their settings."""
    screens = mine.get("screens")
    if screens is not None:
        for i in reversed(range(len(screens))):
            name = str(screens[i].get("name", ""))
            if name.lower().partition(":")[0].rpartition("/")[2] in RETIRED:
                del screens[i]
                changes.append(f"removed screen {name} (no longer available)")
    for key in RETIRED_SECTIONS:
        if key in mine:
            del mine[key]
            changes.append(f"removed [{key}] (its screen is no longer available)")


def update(mine, example, seen: set[str], first_run: bool) -> list[str]:
    """Change `mine` (config.toml, parsed with tomlkit) in place. Returns what changed."""
    import tomlkit

    changes: list[str] = []
    for key, item in example.items():
        if key == "screens":
            continue
        if key not in mine:
            mine.add(tomlkit.nl())
            mine.add(tomlkit.comment(f"{key.upper()} (added from config.example.toml)"))
            mine.add(key, copy.deepcopy(item))
            changes.append(f"added [{key}]")
        elif _is_table(item) and _is_table(mine[key]):
            _merge_table(mine[key], item, key, changes)

    _retire(mine, changes)
    have = {str(s.get("name", "")) for s in mine.get("screens", [])}
    for entry in example.get("screens", []):
        name = str(entry.get("name", ""))
        if not name or ":" in name:
            continue                          # one route or city: depends on your own lists
        if name.lower().rpartition("/")[2] in RETIRED:
            continue
        if name in have:
            seen.add(name)
            continue
        if name in seen:
            continue                          # offered before and you took it off: leave it off
        new = {str(k): v for k, v in entry.unwrap().items()}
        if first_run:
            new["enabled"] = False
        if "screens" not in mine:
            mine["screens"] = settings.table_list([new])
        else:
            mine["screens"].append(new)
        seen.add(name)
        changes.append(f"added screen {name}" + (" (turned off)" if new.get("enabled") is False else ""))
    _breaks_switch(mine, changes)
    return changes


def _breaks_switch(mine, changes: list[str]) -> None:
    """The older [pixelart] between_screens switch becomes the Pixel art between screens
    screen (fun/breaks), keeping its seconds and spacing."""
    p = mine.get("pixelart")
    if p is None or not p.get("between_screens"):
        return
    screens = mine.get("screens")
    entry = next((s for s in screens or [] if str(s.get("name", "")) == "fun/breaks"), None)
    if entry is not None:
        entry["enabled"] = True
    elif screens is None:
        mine["screens"] = settings.table_list([{"name": "fun/breaks", "enabled": True}])
    else:
        screens.append({"name": "fun/breaks", "enabled": True})
    b = mine.get("breaks")
    if b is not None:
        for old, key in (("between_seconds", "seconds"), ("between_every", "every")):
            if old in p:
                settings.put(b, key, int(p[old]))
    settings.put(p, "between_screens", False)
    changes.append('the pixel art between screens is now its own screen, "fun/breaks" (turned on)')


def main(argv: list[str]) -> int:
    import tomlkit

    check = "--check" in argv
    config.ensure()
    if not config.EXAMPLE_PATH.exists():
        print(f"No {config.EXAMPLE_PATH.name} to compare with.")
        return 1
    seen_path = config.CONFIG_PATH.with_name(SEEN_NAME)
    first_run = not seen_path.exists()
    seen = set(json.loads(seen_path.read_text(encoding="utf-8")).get("screens", [])) if not first_run else set()

    mine = tomlkit.parse(config.CONFIG_PATH.read_text(encoding="utf-8"))
    example = tomlkit.parse(config.EXAMPLE_PATH.read_text(encoding="utf-8"))
    changes = update(mine, example, seen, first_run)

    if not changes:
        print("config.toml is up to date.")
    else:
        print(("Would change:" if check else "Changed config.toml:") + "".join(f"\n  {c}" for c in changes))
    if not check:
        if changes:
            settings.save_text(tomlkit.dumps(mine))
        seen_path.write_text(json.dumps({"screens": sorted(seen)}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
