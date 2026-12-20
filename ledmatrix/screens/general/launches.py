"""Upcoming rocket launches with a live T-minus countdown, a pixel picture of the rocket,
and the logos of who's launching (and who it's for): SpaceX, NASA, Rocket Lab, Blue
Origin, ULA by default.

    [rocket] [SPACEX logo] [NASA]  FALCON 9  GO
    [           ] [    ]  T-1D 04:12:33  CAPE CANAVERAL FL
    [           ] [    ]  CREW-12
"""

from __future__ import annotations

import io
import re
from datetime import datetime, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, THREE_LINES, plain
from ...logos import ASSET_DIR, Pixels, draw_logo, load_pixels
from ...sources import launches
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
GOLD: Color = (255, 210, 60)
RED: Color = (255, 70, 60)
GREEN: Color = (60, 220, 90)
CYAN: Color = (0, 200, 255)
GAP = 24
LOGO_W, LOGO_H = 64, 26          # company logos are often wide wordmarks
BADGE = 24                       # who the launch is for (e.g. the NASA "meatball")
CACHE = ASSET_DIR / "cache" / "launch-logos"
STATUS_COLORS = {"Go": GREEN, "Success": GREEN, "In Flight": CYAN, "Hold": RED, "TBD": LABEL, "TBC": GOLD}
US_STATES = {"FL", "CA", "TX", "VA", "AK", "NM"}


def _logo(key: str, url: str, box: tuple[int, int]) -> Pixels | None:
    """A logo fitted into box (w, h), made LED-friendly, cached under assets/cache/."""
    from ...logos import available

    if not available() or not url:
        return None
    path = CACHE / f"{re.sub(r'[^a-z0-9]+', '-', key.lower())}_{box[0]}x{box[1]}.png"
    if not path.exists():
        from PIL import Image

        from ...logos import _lighten_dark_logo, _remove_solid_background
        from ...sources.espn import download

        img = Image.open(io.BytesIO(download(url))).convert("RGBA")
        img = _lighten_dark_logo(_remove_solid_background(img))
        bbox = img.getchannel("A").getbbox()
        if bbox:
            img = img.crop(bbox)
        img.thumbnail(box, Image.LANCZOS)
        def led(r, g, b, a):                                   # dark navy logos: lift them
            peak = max(r, g, b)
            k = 210 / peak if 0 < peak < 170 else 1.0
            return (min(255, round(r * k)), min(255, round(g * k)), min(255, round(b * k)), 255 if a >= 110 else 0)
        img.putdata([led(*px) for px in img.getdata()])
        CACHE.mkdir(parents=True, exist_ok=True)
        img.save(path)
    return load_pixels(path)


def short_place(pad: str) -> str:
    """'SpaceX Starbase, TX, USA' -> 'STARBASE TX'; 'Cape Canaveral SFS, FL, USA' -> 'CAPE
    CANAVERAL FL'; 'Rocket Lab Launch Complex 1, Mahia Peninsula, New Zealand' -> 'NEW ZEALAND'."""
    parts = [p.strip() for p in pad.split(",") if p.strip()]
    if not parts:
        return ""
    if parts[-1] in ("USA", "United States") and len(parts) >= 2:
        place = re.sub(r"\b(SpaceX|SFS|SFB|AFB|Space Force (Station|Base)|Air Force (Station|Base)|"
                       r"Space Center|Spaceport)\b", "", parts[0]).strip()
        state = parts[-2] if parts[-2] in US_STATES or len(parts[-2]) == 2 else ""
        return plain(f"{place} {state}".strip()).upper()
    return plain(parts[-1].replace("People's Republic of ", "")).upper()


def short_mission(name: str) -> str:
    """'Starlink Group 31-3 (Starship Flight 16)' -> 'STARLINK GROUP 31-3'."""
    name = re.sub(r"\s*\([^)]*\)", "", name).strip()
    name = plain(name).upper()
    return name if len(name) <= 30 else name[:29].rstrip() + "."


def _rocket(family: str, rocket: str) -> tuple[list[str], dict[str, Color]]:
    """A little pixel rocket, about 30 tall, roughly in the real one's colors."""
    f = f"{family} {rocket}".lower()
    pal = {"w": (230, 230, 240), "k": (80, 80, 92), "r": (220, 50, 40), "o": (255, 140, 30),
           "b": (60, 120, 230), "s": (170, 175, 190)}
    if "starship" in f:
        art = ["..s..", ".sss.", "sssss", "ksssk"] + ["sssss"] * 21 + ["ksssk", "sssss", "s.s.s", "s...s"]
    elif "electron" in f:
        art = ["..w..", ".kkk.", ".kwk.", ".kwk."] + [".kkk."] * 22 + ["kkkkk", "k...k"]
    elif "new glenn" in f:
        art = ["..w..", ".www.", "wwwww"] + [".bwb."] * 3 + [".www."] * 20 + ["wwwww", "w.w.w", "w...w"]
    elif "sls" in f or "space launch system" in f:
        art = ["...w...", "..www..", "..ooo..", "..ooo..", ".wooow.", "wwoooww"] + ["wwoooww"] * 21 +               ["ww...ww", "w.w.w.w"]
    elif "vulcan" in f or "atlas" in f:
        art = ["..w..", ".www.", ".www."] + [".www."] * 4 + [".ooo."] * 18 + ["ooooo", "o.o.o", "o...o"]
    elif "falcon" in f:
        art = ["..w..", ".www.", ".www.", ".www.", ".kkk."] + [".www."] * 21 + [".kkk.", "kkkkk", "k.k.k"]
        if "heavy" in f:                                   # two side boosters
            art = [("w" if n >= 9 else ".") + row + ("w" if n >= 9 else ".") for n, row in enumerate(art)]
    else:
        art = ["..r..", ".rrr.", ".www."] + [".www."] * 22 + [".rrr.", "wwwww", "w.w.w", "w...w"]
    return art[:30], pal


class LaunchesScreen(Screen):
    refresh_interval = 1800.0
    redraw_every = 1.0

    def __init__(self, count: int = 3, providers: str = "SpaceX, NASA, Rocket Lab, Blue Origin, ULA"):
        self.count = max(1, min(10, int(count)))
        self.providers = [p.strip().lower() for p in str(providers or "").split(",") if p.strip()]
        self.launches: list[launches.Launch] | None = None
        self.provider_logos: dict[int, Pixels | None] = {}
        self.badges: dict[str, Pixels | None] = {}

    def _wanted(self, l: launches.Launch) -> bool:
        if not self.providers:
            return True
        names = [l.provider.lower(), l.provider_short.lower(), "ula" if "united launch" in l.provider.lower() else ""]
        names += [a.lower() for a in l.agencies]
        return any(p == n or p in n for p in self.providers for n in names if n)

    def update_data(self) -> None:
        now = datetime.now(timezone.utc)
        found = [l for l in launches.upcoming() if self._wanted(l)
                 and (l.net - now).total_seconds() > -3 * 3600][:self.count]
        for l in found:
            if l.provider_id and l.provider_id not in self.provider_logos:
                try:
                    path_key = f"agency-{l.provider_id}"
                    cached = CACHE / f"{path_key}_{LOGO_W}x{LOGO_H}.png"
                    url = "" if cached.exists() else launches.agency_logo(l.provider_id)
                    self.provider_logos[l.provider_id] = (load_pixels(cached) if cached.exists()
                                                          else _logo(path_key, url, (LOGO_W, LOGO_H)))
                except Exception:
                    self.provider_logos[l.provider_id] = None      # text only
            for abbr, url in l.agency_logos.items():
                if abbr not in self.badges and abbr.lower() != l.provider_short.lower():
                    try:
                        self.badges[abbr] = _logo(f"badge-{abbr}", url, (BADGE, BADGE))
                    except Exception:
                        self.badges[abbr] = None
        self.launches = found

    # -- drawing ----------------------------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.launches is None:
            return self.draw_status(canvas, "LAUNCHES")
        if not self.launches:
            return canvas.draw_text("NO LAUNCHES COMING UP", 0, THREE_LINES[1], LABEL, FONT_MEDIUM)
        now = datetime.now(timezone.utc)
        x = 0
        for n, l in enumerate(self.launches):
            if n:
                x += GAP
            x = self._card(canvas, x, l, now)
        return x

    def _card(self, canvas: Canvas, left: int, l: launches.Launch, now: datetime) -> int:
        x = left
        art, pal = _rocket(l.family, l.rocket)                 # the rocket itself
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch in pal:
                    canvas.set_pixel(x + dx, 1 + dy, pal[ch])
        secs = (l.net - now).total_seconds()
        if 0 < secs < 3600 and int(now.timestamp()) % 2 == 0:   # engines warming up
            canvas.set_pixel(x + len(art[-1]) // 2, 31, (255, 200, 60))
        x += max(len(r) for r in art) + 5
        logo = self.provider_logos.get(l.provider_id)
        if logo:
            draw_logo(canvas, logo, x, (32 - len(logo)) // 2)
            x += len(logo[0]) + 5
        else:                                                   # no logo: the name instead
            x += canvas.draw_text(plain(l.provider_short or l.provider).upper(), x, THREE_LINES[1],
                                  WHITE, FONT_MEDIUM) + 6
        for abbr in l.agency_logos:                             # who it's for, e.g. NASA
            badge = self.badges.get(abbr)
            if badge:
                draw_logo(canvas, badge, x, (32 - len(badge)) // 2)
                x += len(badge[0]) + 5
                break
        x += 1
        w1 = canvas.draw_text(plain(l.rocket).upper(), x, THREE_LINES[0], WHITE, FONT_MEDIUM)
        if l.status:
            w1 += canvas.draw_text("  " + l.status.upper(), x + w1, THREE_LINES[0],
                                   STATUS_COLORS.get(l.status, LABEL), FONT_MEDIUM)
        clock, clock_color = self._countdown(l, secs)
        w2 = canvas.draw_text(clock, x, THREE_LINES[1], clock_color, FONT_MEDIUM)
        place = short_place(l.pad)
        if place:
            w2 += canvas.draw_text("  " + place, x + w2, THREE_LINES[1], LABEL, FONT_MEDIUM)
        w3 = canvas.draw_text(short_mission(l.mission), x, THREE_LINES[2], LABEL, FONT_MEDIUM)
        return x + max(w1, w2, w3)

    @staticmethod
    def _countdown(l: launches.Launch, secs: float) -> tuple[str, Color]:
        local = l.net.astimezone()
        if l.precision in ("Month", "Quarter", "Half", "Year", "Fiscal Year"):
            return f"NET {local:%b %Y}".upper(), LABEL
        if l.precision == "Day" or (l.status == "TBD" and l.precision not in ("Second", "Minute")):
            return f"{local:%a %b} {local.day}  TIME TBD".upper(), WHITE
        if secs <= 0:
            s = int(-secs)
            if l.status == "In Flight" or s < 3 * 3600:
                return f"LIFTOFF!  T+{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}", CYAN
        s = max(0, int(secs))
        d, rem = divmod(s, 86400)
        h, rem = divmod(rem, 3600)
        m, sec = divmod(rem, 60)
        clock = f"T-{d}D {h:02d}:{m:02d}:{sec:02d}" if d else f"T-{h:02d}:{m:02d}:{sec:02d}"
        return clock, (RED if s < 3600 else GOLD)
