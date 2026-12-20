"""Packers live scoreboard: an 8-bit stadium scoreboard with chasing marquee bulbs,
7-segment score digits, the quarter and game clock, down and distance, who has the
ball, timeouts left, a scrolling last play, and fireworks when the Packers score.

Between games it counts down to the next kickoff, and after a game it shows the final.

    *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *  *
    *  [GB]  PACKERS      4TH   04:12          DOLPHINS  [MIA]  *
    *  [  ]  |2||8| @     3RD & 7  MIA 34       @ |0||7|  [   ]  *
    *  [  ]  ▬ ▬ ▬        K.ALLEN LEFT GUARD...     ▬ ▬ ▬        *
"""

from __future__ import annotations

import math
import random
import time
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw

from ....alerts import Alert
from ....canvas import Frame
from ....fonts import FONT_3X5, FONT_5X7, FONT_TEXT, plain
from ....sources import espn
from ...base import AnimatedScreen
from ...fun.sprites import Particles, mix, paste, scale, text
from ..league_assets import LeagueAssets

GOLD = (255, 190, 30)
AMBER = (255, 150, 0)
CLOCK_RED = (255, 40, 30)
WHITE = (240, 240, 240)
GRAY = (130, 130, 140)
GHOST = 0.13                  # how bright an unlit digit segment shows
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
            "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g", " ": ""}
LOGO = 24
FOOTBALL = [".bbb.", "bwwwb", ".bbb."]


def seven(d: ImageDraw.ImageDraw, ch: str, x: int, y: int, w: int, h: int, t: int, color) -> None:
    """One 7-segment digit, unlit segments faintly visible like a real scoreboard."""
    mid = y + (h - t) // 2
    boxes = {"a": (x + t, y, x + w - 1 - t, y + t - 1), "f": (x, y + t, x + t - 1, mid - 1),
             "b": (x + w - t, y + t, x + w - 1, mid - 1), "g": (x + t, mid, x + w - 1 - t, mid + t - 1),
             "e": (x, mid + t, x + t - 1, y + h - 1 - t), "c": (x + w - t, mid + t, x + w - 1, y + h - 1 - t),
             "d": (x + t, y + h - t, x + w - 1 - t, y + h - 1)}
    lit = SEGMENTS.get(ch, "")
    for name, box in boxes.items():
        d.rectangle(box, fill=color if name in lit else scale(color, GHOST))


def number(d, value: str, x: int, y: int, w: int, h: int, t: int, color, digits: int = 2, gap: int = 3) -> int:
    """A right-aligned number in 7-segment digits (blank digits show as ghosts)."""
    value = value[-digits:].rjust(digits)
    for n, ch in enumerate(value):
        seven(d, ch, x + n * (w + gap), y, w, h, t, color)
    return digits * (w + gap) - gap


def clock(d, value: str, x: int, y: int, color, w: int = 6, h: int = 11, t: int = 1) -> int:
    """'12:34' in small 7-segment digits with a colon. Returns the width."""
    cx = x
    for ch in value:
        if ch == ":":
            d.rectangle([cx, y + h // 3 - 1, cx + 1, y + h // 3], fill=color)
            d.rectangle([cx, y + 2 * h // 3, cx + 1, y + 2 * h // 3 + 1], fill=color)
            cx += 4
        elif ch in SEGMENTS:
            seven(d, ch, cx, y, w, h, t, color)
            cx += w + 2
        else:
            cx += text(d, ch, cx, y + h - 7, color, FONT_5X7) + 2
    return cx - x - 2


def clock_width(value: str, w: int = 6) -> int:
    return sum(4 if ch == ":" else (w + 2 if ch in SEGMENTS else FONT_5X7.text_width(ch) + 2)
               for ch in value) - 2


def _ordinal(n: int) -> str:
    return {1: "1ST", 2: "2ND", 3: "3RD", 4: "4TH"}.get(n, "OT" if n > 4 else "")


def _pixels_image(pixels) -> Image.Image | None:
    if not pixels:
        return None
    img = Image.new("RGBA", (len(pixels[0]), len(pixels)), (0, 0, 0, 0))
    px = img.load()
    for y, row in enumerate(pixels):
        for x, c in enumerate(row):
            if c is not None:
                px[x, y] = (*c, 255)
    return img


class LiveScoreboardScreen(AnimatedScreen):
    fps = 20.0

    def __init__(self, team: str = "GB", name: str = "PACKERS", only_live: bool = False):
        super().__init__()
        self.team = team.upper()
        self.team_name = name.upper()
        self.only_live = only_live
        self.assets = LeagueAssets("football", "nfl", LOGO)
        self.game: espn.LiveGame | None = None          # this week's game, if any
        self.next: espn.Game | None = None              # next game on the schedule
        self.last: espn.Game | None = None              # last final
        self._season_at = 0.0
        self.refresh_interval = 300.0
        self.rng = random.Random()
        self.fx = Particles()
        self.party_until = 0.0
        self.logos: dict[str, Image.Image | None] = {}
        self._board: Image.Image | None = None
        self._board_key = None
        self._bulbs: list[Image.Image] = []
        self._marquee: Image.Image | None = None
        self._marquee_text = ""
        self.t = 0.0

    # -- data ---------------------------------------------------------------------------

    def update_data(self) -> None:
        games = espn.scoreboard("football", "nfl")
        mine = next((g for g in games if self.team in (g.home.abbr, g.away.abbr)), None)
        if time.monotonic() - self._season_at > 1800 or mine is None or mine.state == "post":
            season = espn.team_season("football", "nfl", self.team.lower())
            self.next = next((g for g in season.games if g.state == "pre"), None)
            finals = [g for g in season.games if g.state == "post"]
            self.last = finals[-1] if finals else None
            self._season_at = time.monotonic()
        before = self.game
        if mine and before and before.id == mine.id and mine.state == "in":
            us_now, us_then = self._side(mine, True), self._side(before, True)
            gained = _points(us_now.score) - _points(us_then.score)
            if gained > 0:
                self.party_until = time.monotonic() + 10.0
                title = "TOUCHDOWN!" if gained >= 6 else ("FIELD GOAL!" if gained == 3 else
                                                          ("SAFETY!" if gained == 2 else "SCORE!"))
                if gained != 1:
                    them = self._side(mine, False)
                    self.pending_alert = Alert(
                        title, f"{self.team_name} {us_now.score}   {them.name.upper()} {them.score}",
                        colors=((0, 70, 40), (0, 0, 0)), text_color=GOLD, seconds=8.0,
                        logo=self.assets.logo(self.team))
        self.game = mine
        abbrs = [self.team]
        for g in (mine, self.next, self.last):
            if g is not None:
                abbrs += [g.home.abbr, g.away.abbr] if isinstance(g, espn.LiveGame) else [g.us.abbr, g.them.abbr]
        self.assets.load(abbrs)
        self.logos = {a: _pixels_image(self.assets.logo(a)) for a in set(abbrs)}
        live = mine is not None and mine.state == "in"
        soon = self.next and self.next.start - datetime.now(timezone.utc) < timedelta(minutes=20)
        self.refresh_interval = 15.0 if live else (60.0 if soon else 600.0)
        self.hold = 16.0 if live else 9.0

    def _side(self, g: espn.LiveGame, ours: bool) -> espn.Side:
        us_home = g.home.abbr == self.team
        return (g.home if us_home else g.away) if ours else (g.away if us_home else g.home)

    def draw(self, canvas):
        if self.only_live and not (self.game and self.game.state == "in"):
            return 0
        return super().draw(canvas)

    # -- what to show -----------------------------------------------------------------------

    def _mode(self) -> str:
        g = self.game
        if g and g.state == "in":
            return "live"
        if g and g.state == "post":
            return "final"
        if self.last and (datetime.now(timezone.utc) - self.last.start) < timedelta(hours=30):
            return "final-season"
        return "next"

    # -- every frame ------------------------------------------------------------------------

    def start(self) -> None:
        self.t = 0.0

    def render(self, dt: float) -> Frame:
        self.t += dt
        w = self.panel_width
        if not self._bulbs or self._bulbs[0].width != w:
            self._bulbs = [self._bulb_ring(w, phase) for phase in range(4)]
        key = (id(self.game), self.data_version, int(time.time()), w)
        if key != self._board_key:
            self._board = self._draw_board(w)
            self._board_key = key
        img = self._board.copy()
        partying = time.monotonic() < self.party_until
        speed = 16 if partying else 6
        ring = self._bulbs[int(self.t * speed) % 4]
        img.paste(ring, (0, 0), ring)
        if self._marquee is not None:                     # the last play scrolls through the middle
            x0, x1, y = self._marquee_box
            tw = self._marquee.width
            left = x1 - int(self.t * 22) % (tw + x1 - x0)
            sx0, sx1 = max(x0, left), min(x1, left + tw)
            if sx1 > sx0:
                crop = self._marquee.crop((sx0 - left, 0, sx1 - left, self._marquee.height))
                img.paste(crop, (sx0, y), crop)
        if partying:
            if self.rng.random() < dt * 8:
                self.fx.burst(self.rng, self.rng.uniform(10, w - 10), self.rng.uniform(4, 20), 18,
                              [GOLD, (40, 200, 90), WHITE], 32, 1.0, 22)
        self.fx.step(dt)
        self.fx.draw(ImageDraw.Draw(img))
        return Frame(w, 32, img.tobytes())

    def _bulb_ring(self, w: int, phase: int) -> Image.Image:
        """The marquee lights around the edge; four phases make them chase."""
        img = Image.new("RGBA", (w, 32), (0, 0, 0, 0))
        px = img.load()
        spots = [(x, 0) for x in range(0, w, 2)] + [(w - 1, y) for y in range(2, 32, 2)] + \
                [(x, 31) for x in range(w - 2, -1, -2)] + [(0, y) for y in range(30, 0, -2)]
        for n, (x, y) in enumerate(spots):
            on = (n + phase) % 4 < 2
            px[x, y] = (*(GOLD if on else (70, 45, 5)), 255)
        return img

    # -- the board (redrawn when the data or the second changes) ---------------------------------

    def _draw_board(self, w: int) -> Image.Image:
        img = Image.new("RGB", (w, 32), (0, 0, 0))
        d = ImageDraw.Draw(img)
        self._marquee = None
        mode = self._mode()
        if mode in ("live", "final"):
            g = self.game
            us, them = self._side(g, True), self._side(g, False)
            self._teams(img, d, w, us, them, us.score, them.score, g.possession if mode == "live" else "",
                        g.timeouts if mode == "live" else {})
            if mode == "live":
                self._live_center(img, d, w, g)
            else:
                self._final_center(d, w, us, them)
        elif mode == "final-season":
            g = self.last
            self._teams(img, d, w, g.us, g.them, g.us.score, g.them.score, "", {})
            self._final_center(d, w, g.us, g.them)
        else:
            g = self.next
            if g is None:
                self._teams(img, d, w, espn.Side(self.team, self.team_name.title(), "home"), None, "", "", "", {})
                self._center_text(d, w, ["NO GAMES", "SCHEDULED"])
            else:
                self._teams(img, d, w, g.us, g.them, "", "", "", {})
                self._next_center(d, w, g)
        return img

    def _teams(self, img, d, w, us, them, us_score, them_score, possession, timeouts):
        full = w >= 256
        digit_w, digit_h = (12, 17) if w >= 128 else (8, 13)
        for side, right in ((us, False), (them, True)):
            if side is None:
                continue
            logo = self.logos.get(side.abbr) if full else None
            name = (self.team_name if side.abbr == self.team else side.name.upper()) if full else side.abbr
            color = self.assets.color(side.abbr)
            if right:
                x_logo = w - 3 - LOGO
                inner = (x_logo - 4) if logo else w - 4
            else:
                x_logo = 3
                inner = (x_logo + LOGO + 4) if logo else 4
            if logo:
                paste(img, logo, x_logo, 4)
            nw = FONT_5X7.text_width(name)
            text(d, name, inner - nw if right else inner, 3, color, FONT_5X7)
            score = us_score if side is us else them_score
            sw = 2 * (digit_w + 3) - 3
            sx = inner - sw if right else inner
            number(d, score, sx, 11, digit_w, digit_h, 2, GOLD)
            if possession and possession == side.abbr:
                ball_x = sx - 8 if right else sx + sw + 3
                for yy, row in enumerate(FOOTBALL):
                    for xx, ch in enumerate(row):
                        if ch != ".":
                            d.point((ball_x + xx, 17 + yy), fill=(150, 80, 30) if ch == "b" else WHITE)
            if side.abbr in timeouts:
                for k in range(3):
                    tx = (inner - 3 - k * 6) if right else (inner + k * 6)
                    lit = k < timeouts[side.abbr]
                    d.rectangle([tx - (3 if right else 0), 29, tx + (0 if right else 3), 29],
                                fill=GOLD if lit else (60, 40, 5))
        self._center_span = (4 + (LOGO + 4 if full else 0) + 2 * (digit_w + 3) + 12,
                             w - 4 - (LOGO + 4 if full else 0) - 2 * (digit_w + 3) - 12)

    def _center_text(self, d, w, lines, colors=None):
        x0, x1 = self._center_span
        colors = colors or [GOLD, WHITE, GRAY]
        ys = {1: [12], 2: [7, 17], 3: [3, 12, 22]}[len(lines)]
        for n, (line, y) in enumerate(zip(lines, ys)):
            tw = FONT_5X7.text_width(line)
            if tw <= x1 - x0:
                text(d, line, (x0 + x1 - tw) // 2, y, colors[n % len(colors)], FONT_5X7)

    def _live_center(self, img, d, w, g: espn.LiveGame):
        x0, x1 = self._center_span
        cx = (x0 + x1) // 2
        quarter = _ordinal(g.period)
        clk = g.clock if ":" in g.clock else g.clock or "0:00"
        clk = clk.rjust(5, "0") if len(clk) <= 5 else clk
        cw = clock_width(clk)
        qw = FONT_5X7.text_width(quarter)
        total = qw + 6 + cw
        start = cx - total // 2
        if x1 - x0 >= total:
            text(d, quarter, start, 5, WHITE, FONT_5X7)
            clock(d, clk, start + qw + 6, 2, CLOCK_RED)
        if g.down_text or g.ball_on:
            line = plain(f"{g.down_text}  {g.ball_on}".strip()).upper()
            if g.red_zone and int(time.time()) % 2 == 0:
                line = "RED ZONE"
            tw = FONT_5X7.text_width(line)
            if tw <= x1 - x0:
                text(d, line, cx - tw // 2, 15, (255, 60, 60) if g.red_zone else AMBER, FONT_5X7)
        if g.last_play and x1 - x0 >= 60:
            words = "".join(ch if ch in FONT_3X5.glyphs else ("-" if ch in "&" else "")
                            for ch in plain(g.last_play).upper()).strip()
            if words != self._marquee_text or self._marquee is None:
                self._marquee_text = words
                tw = FONT_3X5.text_width(words)
                m = Image.new("RGBA", (tw + 2, 5), (0, 0, 0, 0))
                text(ImageDraw.Draw(m), words, 0, 0, (*GRAY, 255), FONT_3X5)   # type: ignore[arg-type]
                self._marquee_img_cache = m
            self._marquee = self._marquee_img_cache
            self._marquee_box = (x0, x1, 24)

    def _final_center(self, d, w, us: espn.Side, them: espn.Side):
        ours, theirs = _points(us.score), _points(them.score)
        result = "WIN!" if ours > theirs else ("LOSS" if ours < theirs else "TIE")
        x0, x1 = self._center_span
        cx = (x0 + x1) // 2
        blink = int(time.time()) % 2 == 0
        tw = FONT_TEXT.text_width("FINAL")
        if x1 - x0 >= tw:
            text(d, "FINAL", cx - tw // 2, 4 - FONT_TEXT.cap_top, GOLD if blink else AMBER, FONT_TEXT)
        line = f"{self.team_name} {result}" if x1 - x0 >= FONT_5X7.text_width(f"{self.team_name} {result}") else result
        tw = FONT_5X7.text_width(line)
        color = (60, 230, 90) if result == "WIN!" else ((255, 70, 70) if result == "LOSS" else WHITE)
        text(d, line, cx - tw // 2, 20, color, FONT_5X7)

    def _next_center(self, d, w, g: espn.Game):
        x0, x1 = self._center_span
        cx = (x0 + x1) // 2
        left = g.start - datetime.now(timezone.utc)
        secs = max(0, int(left.total_seconds()))
        days, rem = divmod(secs, 86400)
        hours, rem = divmod(rem, 3600)
        mins, s = divmod(rem, 60)
        countdown = f"{days}D {hours:02d}:{mins:02d}" if days else f"{hours:02d}:{mins:02d}:{s:02d}"
        label = "NEXT GAME" + ("" if x1 - x0 < 110 else ("  @ " if g.us.home_away == "away" else "  VS ")
                               + g.them.abbr)
        tw = FONT_5X7.text_width(label)
        if tw <= x1 - x0:
            text(d, label, cx - tw // 2, 2, WHITE, FONT_5X7)
        cw = clock_width(countdown)
        if cw <= x1 - x0:
            clock(d, countdown, cx - cw // 2, 11, CLOCK_RED)
        local = g.start.astimezone()
        when = f"{local:%a %b} {local.day}  {local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}"
        if g.broadcast:
            when += f"  {g.broadcast}"
        when = when.upper()
        tw = FONT_3X5.text_width(when)
        if tw <= x1 - x0:
            text(d, when, cx - tw // 2, 25, GRAY, FONT_3X5)


def _points(score: str) -> int:
    try:
        return int(score)
    except (TypeError, ValueError):
        return 0
