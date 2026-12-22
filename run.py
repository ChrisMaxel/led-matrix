"""Start the LED matrix display.

All settings live in config.toml: which screens show and when ([[screens]]), the
panel ([display]), and each screen's own settings. Change them on the web page
(http://localhost:8080 on this computer, or the address the status screen shows)
or edit config.toml; the display picks up changes within a second.

    python run.py                              # run with the settings in config.toml
    python run.py --list                       # every screen you can use
    python run.py --screens weather,stocks     # try other screens without changing config.toml
    python run.py --display terminal           # simulator, even if config.toml says rgbmatrix
    python run.py --seconds 10                 # quit after 10 seconds
    python run.py --no-web                     # without the settings web page
    python run.py --no-boot                    # skip the start-up screen
    python run.py --panels 2                   # a 2-panel display (128 wide), whatever config.toml says
    python run.py --screens art/farm --weather snow --time night    # a pixel-art scene in any weather
"""

from __future__ import annotations

import argparse

from ledmatrix.controller import Controller
from ledmatrix.screens import registry
from ledmatrix.screens.fun import sky


def main() -> None:
    p = argparse.ArgumentParser(description="LED matrix info display")
    p.add_argument("--screens", help="comma-separated screens to show instead of config.toml's [[screens]]")
    p.add_argument("--display", choices=["terminal", "rgbmatrix"], help="override [display] display")
    p.add_argument("--seconds", type=float, help="quit after this many seconds")
    p.add_argument("--no-web", action="store_true", help="don't start the settings web page")
    p.add_argument("--no-boot", action="store_true", help="skip the start-up screen")
    p.add_argument("--panels", type=int, help="override [display] panels (e.g. 2 for a smaller simulator)")
    p.add_argument("--list", action="store_true", help="list every available screen")
    p.add_argument("--weather", choices=[k for k in sky.LOOKS if k != "live"],
                   help="show the weather scenes (art/farm, art/lake...) in this weather")
    p.add_argument("--time", choices=["day", "sunset", "night"], help="... at this time of day")
    args = p.parse_args()

    if args.list:
        print("Available screens:\n" + registry.describe())
        return
    sky.forced_look, sky.forced_time = args.weather or "", args.time or ""

    screens = [n.strip() for n in args.screens.split(",") if n.strip()] if args.screens else None
    Controller(screens, args.display, web=not args.no_web,
               boot_screen=False if args.no_boot else None, panels=args.panels).run(args.seconds)


if __name__ == "__main__":
    main()
