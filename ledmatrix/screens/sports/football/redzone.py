"""Every NFL game where a team is inside the opponent's 20, with a mini field.

When no real game has a team in the red zone, a simulated drive plays out
instead (marked "SIM" in the banner), so the screen always has something to show.
"""

from __future__ import annotations

import random
import time

from ....canvas import Canvas, Color
from ....fonts import FONT_3X5, FONT_5X7, FONT_MEDIUM
from ....sources import espn
from ....logos import draw_logo
from ...base import Screen
from ..league_assets import LeagueAssets

WHITE: Color = (235, 235, 235)
YELLOW: Color = (255, 200, 0)
BANNER: Color = (170, 0, 0)
BANNER_DIM: Color = (255, 150, 150)
GREEN_TEXT: Color = (60, 200, 90)

# Layout: a slim title banner, then two 12-pixel lines with 12x12 logos.
LOGO = 12
BANNER_H = 7                 # rows 0-6, 3x5 title text
LOGO_Y = (8, 20)             # logos rows 8-19 and 20-31
FONT = FONT_MEDIUM
TEXT_Y = (FONT.top_for(LOGO_Y[0], LOGO), FONT.top_for(LOGO_Y[1], LOGO))  # centered on each logo
BLOCK_GAP = 16               # between games when several are in the red zone

# Mini field: the last 25 yards + goal line + end zone, 1 pixel per yard.
FIELD_YARDS = 25
END_ZONE_W = 5
FIELD_TOP, FIELD_H = 9, 22
GRASS: Color = (0, 80, 20)
RED_ZONE_GRASS: Color = (110, 10, 10)
SCRIMMAGE: Color = (80, 140, 255)
BALL: Color = (220, 130, 50)

POSSESSION_ARROW = ["..#..", ".###.", "#####", ".###.", "..#.."]

REAL_CHECK_LIVE = 15.0       # seconds between ESPN checks while games are on
REAL_CHECK_IDLE = 60.0       # ... while nothing is on
SIM_PLAY_SECONDS = 4.0       # one simulated play every few seconds


def period_label(period: int) -> str:
    return f"Q{period}" if period <= 4 else "OT"


def ordinal(n: int) -> str:
    return {1: "1ST", 2: "2ND", 3: "3RD"}.get(n, f"{n}TH")


def _dim(color: Color, k: float) -> Color:
    return tuple(round(c * k) for c in color)  # type: ignore[return-value]


class DriveSimulator:
    """Plays out believable red-zone drives: gains, first downs, TDs, field goals."""

    def __init__(self, away: str = "KC", home: str = "SEA"):
        self.away, self.home = away, home
        self.scores = {away: 16, home: 33}
        self.period, self.clock = 2, 195  # Q2 3:15
        self.banner_note = ""
        self.finished = False
        self._start_drive(home)

    def _start_drive(self, offense: str) -> None:
        self.offense = offense
        self.ytg = random.randint(12, 20)
        self.down, self.distance = 1, 10
        self.banner_note = ""

    def _other(self, team: str) -> str:
        return self.away if team == self.home else self.home

    def step(self) -> None:
        if self.banner_note:  # last play scored: next team takes over
            self._start_drive(self._other(self.offense))
            return

        gain = random.choice([-3, -1, 0, 0, 1, 2, 3, 3, 4, 5, 6, 7, 9, 12, 16])
        self.clock -= random.randint(12, 40)
        if self.clock <= 0:
            if self.period >= 4:
                self.finished = True  # the screen starts a new matchup
                self.clock = 0
                return
            self.period += 1
            self.clock = 900
        self.ytg = min(FIELD_YARDS, self.ytg - gain)

        if self.ytg <= 0:
            self.scores[self.offense] += 7
            self.banner_note = "TOUCHDOWN!"
        elif gain >= self.distance:
            self.down, self.distance = 1, min(10, self.ytg)
        else:
            self.down += 1
            self.distance -= gain
            if self.down > 4:
                self.scores[self.offense] += 3
                self.banner_note = "FIELD GOAL"

    def game(self) -> espn.LiveGame:
        if self.banner_note:
            down_text = self.banner_note
        else:
            to_go = "GOAL" if self.distance >= self.ytg else str(self.distance)
            down_text = f"{ordinal(self.down)} & {to_go}"
        return espn.LiveGame(
            id="sim", state="in", period=self.period,
            clock=f"{self.clock // 60}:{self.clock % 60:02d}",
            away=espn.Side(self.away, "", "away", str(self.scores[self.away])),
            home=espn.Side(self.home, "", "home", str(self.scores[self.home])),
            possession=self.offense, down_text=down_text,
            yards_to_goal=max(0, self.ytg), distance=self.distance, red_zone=True,
        )


class RedZoneScreen(Screen):
    refresh_interval = SIM_PLAY_SECONDS

    def __init__(self, sport: str = "football", league: str = "nfl",
                 simulate: bool = True, demo: bool = False):
        """simulate: play a fake drive when no real game is in the red zone.
        demo: always simulate, never check ESPN (for testing the look)."""
        self.sport = sport
        self.league = league
        self.simulate = simulate or demo
        self.demo = demo
        self.assets = LeagueAssets(sport, league, logo_size=LOGO)
        self.games: list[espn.LiveGame] = []
        self.simulated = False
        self._sim: DriveSimulator | None = None
        self._real: list[espn.LiveGame] = []
        self._any_live = False
        self._last_check = 0.0

    def update_data(self) -> None:
        now = time.monotonic()
        check_every = REAL_CHECK_LIVE if self._any_live else REAL_CHECK_IDLE
        if not self.demo and now - self._last_check >= check_every:
            self._last_check = now
            all_games = espn.scoreboard(self.sport, self.league)
            self._any_live = any(g.state == "in" for g in all_games)
            self._real = [g for g in all_games if g.state == "in" and g.red_zone]

        if self._real:
            games, self.simulated = self._real, False
            self.refresh_interval = REAL_CHECK_LIVE
        elif self.simulate:
            if self._sim is None or self._sim.finished:
                self._sim = self._new_simulator()
            else:
                self._sim.step()
            games, self.simulated = [self._sim.game()], True
            self.refresh_interval = SIM_PLAY_SECONDS
        else:
            games, self.simulated = [], False
            self.refresh_interval = REAL_CHECK_LIVE if self._any_live else REAL_CHECK_IDLE

        self.assets.load([s.abbr for g in games for s in (g.away, g.home)])
        self.games = games

    def _new_simulator(self) -> DriveSimulator:
        self.assets.load([])  # fetch the team list so we can pick a random matchup
        if len(self.assets.teams) >= 2:
            away, home = random.sample(sorted(self.assets.teams), 2)
            return DriveSimulator(away, home)
        return DriveSimulator()

    # -- drawing -----------------------------------------------------------
    #
    #  [============== RED ZONE · SIM ===================]
    #  [logo] KC    16   Q2 3:15    18 [mini field ]
    #  [logo] SEA ◆ 33   1ST & 10   YD [  ▌  |  EZ ]

    def draw(self, canvas: Canvas) -> int:
        x = 0
        for i, game in enumerate(self.games):
            if i:
                x += BLOCK_GAP
            x = self._draw_game(canvas, game, x)
        return x

    def _draw_game(self, canvas: Canvas, game: espn.LiveGame, left: int) -> int:
        sides = ((game.away, 0), (game.home, 1))

        # Teams: [logo] ABBR ◆  score
        logos = [self.assets.logo(s.abbr) for s, _ in sides]
        name_x = left + (LOGO + 3 if any(logos) else 0)
        for logo, (side, line) in zip(logos, sides):
            if logo:
                draw_logo(canvas, logo, left, LOGO_Y[line])
        names_w = max(canvas.draw_text(s.abbr, name_x, TEXT_Y[line], self.assets.color(s.abbr), FONT)
                      for s, line in sides)
        arrow_x = name_x + names_w + 2
        for side, line in sides:
            if side.abbr == game.possession:
                arrow_y = TEXT_Y[line] + FONT.cap_top + (FONT.cap_height - len(POSSESSION_ARROW)) // 2
                self._draw_art(canvas, POSSESSION_ARROW, arrow_x, arrow_y, YELLOW)
        score_x = arrow_x + len(POSSESSION_ARROW[0]) + 4
        score_w = max(FONT.text_width(s.score) for s, _ in sides)
        for side, line in sides:
            canvas.draw_text(side.score, score_x + score_w - FONT.text_width(side.score),
                             TEXT_Y[line], WHITE, FONT)

        # Clock and down & distance.
        x = score_x + score_w + 8
        w1 = canvas.draw_text(f"{period_label(game.period)} {game.clock}", x, TEXT_Y[0], WHITE, FONT)
        w2 = canvas.draw_text(game.down_text.upper(), x, TEXT_Y[1], YELLOW, FONT)
        x += max(w1, w2) + 8

        # Yards to go, stacked: "18" over "YD".
        yards = str(game.yards_to_goal)
        label_w = max(FONT_5X7.text_width(yards), FONT_5X7.text_width("YD"))
        canvas.draw_text(yards, x + label_w - FONT_5X7.text_width(yards), 11, GREEN_TEXT, FONT_5X7)
        canvas.draw_text("YD", x + label_w - FONT_5X7.text_width("YD"), 22, GREEN_TEXT, FONT_5X7)
        x += label_w + 3

        defense = game.home.abbr if game.possession == game.away.abbr else game.away.abbr
        right = self._draw_field(canvas, game, x, defense)

        # Title banner across the whole block.
        canvas.fill_rect(left, 0, right - left, BANNER_H, BANNER)
        title = "RED ZONE"
        title_w = FONT_3X5.text_width(title)
        canvas.draw_text(title, left + (right - left - title_w) // 2, 1, WHITE, FONT_3X5)
        if self.simulated:
            note_w = FONT_3X5.text_width("SIM")
            canvas.draw_text("SIM", right - note_w - 2, 1, BANNER_DIM, FONT_3X5)
        return right

    def _draw_field(self, canvas: Canvas, game: espn.LiveGame, x0: int, defense: str) -> int:
        """Field runs left to right toward the end zone. Column c = (25 - c) yards to go."""
        goal_col = FIELD_YARDS
        end_zone = _dim(self.assets.color(defense), 0.55)
        for c in range(FIELD_YARDS + 1 + END_ZONE_W):
            yard = FIELD_YARDS - c
            if c > goal_col:
                color = end_zone
            elif c == goal_col:
                color = WHITE
            else:
                color = RED_ZONE_GRASS if yard <= 20 else GRASS
            canvas.fill_rect(x0 + c, FIELD_TOP, 1, FIELD_H, color)

        ytg = max(0, min(FIELD_YARDS, game.yards_to_goal))
        ball_col = x0 + goal_col - ytg
        if 0 < game.distance < ytg:  # first-down line (none on "& Goal")
            canvas.fill_rect(ball_col + game.distance, FIELD_TOP, 1, FIELD_H, YELLOW)
        if ytg > 0:
            canvas.fill_rect(ball_col, FIELD_TOP, 1, FIELD_H, SCRIMMAGE)
        canvas.fill_rect(ball_col - 1, FIELD_TOP + FIELD_H // 2 - 1, 3, 2, BALL)
        return x0 + FIELD_YARDS + 1 + END_ZONE_W

    @staticmethod
    def _draw_art(canvas: Canvas, art: list[str], x: int, y: int, color: Color) -> None:
        for dy, row in enumerate(art):
            for dx, ch in enumerate(row):
                if ch == "#":
                    canvas.set_pixel(x + dx, y + dy, color)
