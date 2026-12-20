"""Upcoming rocket launches with a live T-minus countdown and a pixel rocket for each
(SpaceX, NASA, Rocket Lab, Blue Origin, ULA by default; pick on the web page).

    [rocket] SPACEX  STARSHIP          GO
    [rocket] T-00:42:13
    [rocket] STARLINK GROUP 31-3  STARBASE, TX
"""

from __future__ import annotations

from datetime import datetime, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, THREE_LINES, plain
from ...sources import launches
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
GOLD: Color = (255, 210, 60)
RED: Color = (255, 70, 60)
GREEN: Color = (60, 220, 90)
CYAN: Color = (0, 200, 255)
GAP = 24
PROVIDER_COLORS = {"spacex": (220, 220, 235), "rocket lab": (120, 180, 255), "blue origin": (80, 150, 255),
                   "united launch alliance": (255, 150, 40), "nasa": (90, 140, 255)}
STATUS_COLORS = {"Go": GREEN, "Success": GREEN, "In Flight": CYAN, "Hold": RED, "TBD": LABEL, "TBC": GOLD}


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
        core = ["..w..", ".www.", ".www.", ".www.", ".kkk."] + [".www."] * 21 + [".kkk.", "kkkkk", "k.k.k"]
        if "heavy" in f:                                   # two side boosters
            core = [("w" if n >= 9 else ".") + row + ("w" if n >= 9 else ".") for n, row in enumerate(core)]
        art = core
    else:
        art = ["..r..", ".rrr.", ".www."] + [".www."] * 22 + [".rrr.", "wwwww", "w.w.w", "w...w"]
    return art[:30], pal


class LaunchesScreen(Screen):
    refresh_interval = 1800.0
    redraw_every = 1.0

    def __init__(self, count: int = 4, providers: str = "SpaceX, NASA, Rocket Lab, Blue Origin, ULA"):
        self.count = max(1, min(10, int(count)))
        self.providers = [p.strip().lower() for p in str(providers or "").split(",") if p.strip()]
        self.launches: list[launches.Launch] | None = None

    def _wanted(self, l: launches.Launch) -> bool:
        if not self.providers:
            return True
        names = [l.provider.lower(), l.provider_short.lower(), "ula" if "united launch" in l.provider.lower() else ""]
        names += [a.lower() for a in l.agencies]
        return any(p == n or p in n for p in self.providers for n in names if n)

    def update_data(self) -> None:
        now = datetime.now(timezone.utc)
        found = [l for l in launches.upcoming() if self._wanted(l)
                 and (l.net - now).total_seconds() > -3 * 3600]
        self.launches = found[:self.count]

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
        art, pal = _rocket(l.family, l.rocket)
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch in pal:
                    canvas.set_pixel(left + dx, 1 + dy, pal[ch])
        secs = (l.net - now).total_seconds()
        if 0 < secs < 3600 and int(now.timestamp()) % 2 == 0:                   # engines warming up
            canvas.set_pixel(left + len(art[-1]) // 2, 31, (255, 200, 60))
        x = left + max(len(r) for r in art) + 5
        provider = plain(l.provider_short if len(l.provider) > 22 else l.provider).upper()
        color = next((c for k, c in PROVIDER_COLORS.items() if k in l.provider.lower()), WHITE)
        w1 = canvas.draw_text(provider + "  ", x, THREE_LINES[0], color, FONT_MEDIUM)
        w1 += canvas.draw_text(plain(l.rocket).upper(), x + w1, THREE_LINES[0], WHITE, FONT_MEDIUM)
        if l.status:
            w1 += canvas.draw_text("  " + l.status.upper(), x + w1, THREE_LINES[0],
                                   STATUS_COLORS.get(l.status, LABEL), FONT_MEDIUM)
        clock, clock_color = self._countdown(l, secs)
        w2 = canvas.draw_text(clock, x, THREE_LINES[1], clock_color, FONT_MEDIUM)
        where = plain(l.pad.split(",")[0] if l.pad else "").upper()
        w3 = canvas.draw_text(plain(l.mission).upper() + (f"  {where}" if where else ""), x, THREE_LINES[2],
                              LABEL, FONT_MEDIUM)
        return x + max(w1, w2, w3)

    @staticmethod
    def _countdown(l: launches.Launch, secs: float) -> tuple[str, Color]:
        local = l.net.astimezone()
        if l.precision in ("Month", "Quarter", "Half", "Year", "Fiscal Year"):
            return f"NET {local:%b %Y}".upper(), LABEL
        if l.precision == "Day" or l.status in ("TBD",) and l.precision not in ("Second", "Minute"):
            return f"{local:%a %b} {local.day}  TIME TBD".upper(), WHITE
        if secs <= 0:
            s = int(-secs)
            if l.status == "In Flight" or s < 3 * 3600:
                return f"LIFTOFF!  T+{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}", CYAN
        s = int(secs)
        d, rem = divmod(s, 86400)
        h, rem = divmod(rem, 3600)
        m, sec = divmod(rem, 60)
        clock = (f"T-{d}D {h:02d}:{m:02d}:{sec:02d}" if d else f"T-{h:02d}:{m:02d}:{sec:02d}")
        return clock, (RED if s < 3600 else GOLD)
