"""Conference playoff picture: division leaders, wild cards, and teams in the hunt,
each with ESPN FPI odds of making the playoffs."""

from __future__ import annotations

from ....canvas import Canvas, Color
from ....fonts import BIG_Y, FONT_BIG, TWO_LINES
from ....logos import draw_logo
from ....sources import espn
from ...base import Screen
from ..league_assets import LeagueAssets

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)

TEXT_Y = TWO_LINES
CARD_GAP = 12
SECTION_GAP = 24
HUNT_MIN_PCT = 1.0     # "in the hunt" = outside the top 7 with at least this chance
HUNT_MAX_TEAMS = 6


def odds_color(pct: float) -> Color:
    if pct >= 75:
        return (60, 220, 90)     # green: likely in
    if pct >= 40:
        return (255, 210, 0)     # yellow: coin flip
    if pct >= 15:
        return (255, 140, 0)     # orange: long shot
    return (255, 70, 70)         # red: very unlikely


def pct_label(pct: float) -> str:
    if pct >= 99.5:
        return ">99%" if pct < 100 else "100%"
    if 0 < pct < 0.5:
        return "<1%"
    return f"{round(pct)}%"


class PlayoffScreen(Screen):
    refresh_interval = 1800.0  # every 30 minutes

    def __init__(self, conference: str = "NFC", highlight: str = ""):
        self.conference = conference.upper()
        self.highlight = highlight.upper()   # e.g. "GB": underlined in team accent color
        self.assets = LeagueAssets("football", "nfl")
        self.teams: list[espn.PlayoffTeam] | None = None

    def update_data(self) -> None:
        teams = espn.playoff_picture(self.conference)
        self.assets.load([t.abbr for t in teams])
        self.teams = teams

    # -- drawing -----------------------------------------------------------
    #
    #  N F C  PLAYOFF   DIVISION  [logo] 1 SF 9-1   ...   WILD   [logo] 5 CHI 8-2  ...
    #  (big)  PICTURE   LEADERS   [logo] ODDS 100%  ...   CARD   [logo] ODDS 89%   ...

    def draw(self, canvas: Canvas) -> int:
        if self.teams is None:
            return self.draw_status(canvas, "PLAYOFFS")

        leaders = [t for t in self.teams if 1 <= t.seed <= 4]
        wild = [t for t in self.teams if 5 <= t.seed <= 7]
        hunt = [t for t in self.teams if t.seed > 7 and (t.playoff_pct or 0) >= HUNT_MIN_PCT][:HUNT_MAX_TEAMS]

        x = canvas.draw_text(self.conference, 0, BIG_Y, WHITE, FONT_BIG) + 6
        x += max(canvas.draw_text("PLAYOFF", x, TEXT_Y[0], LABEL),
                 canvas.draw_text("PICTURE", x, TEXT_Y[1], LABEL))
        for (top, bottom), teams in ((("DIVISION", "LEADERS"), leaders),
                                     (("WILD", "CARD"), wild),
                                     (("IN THE", "HUNT"), hunt)):
            if not teams:
                continue
            x += SECTION_GAP
            x += max(canvas.draw_text(top, x, TEXT_Y[0], WHITE),
                     canvas.draw_text(bottom, x, TEXT_Y[1], WHITE)) + CARD_GAP
            for i, team in enumerate(teams):
                if i:
                    x += CARD_GAP
                x = self._draw_card(canvas, team, x)
        return x

    def _draw_card(self, canvas: Canvas, team: espn.PlayoffTeam, left: int) -> int:
        """[logo]  7 GB 6-4
           [logo]  ODDS 31%"""
        x = left
        logo = self.assets.logo(team.abbr)
        if logo:
            x += draw_logo(canvas, logo, x, 1) + 4
        w = canvas.draw_text(f"{team.seed} ", x, TEXT_Y[0], LABEL)
        w += canvas.draw_text(team.abbr, x + w, TEXT_Y[0], self.assets.color(team.abbr))
        w += canvas.draw_text(" " + team.record, x + w, TEXT_Y[0], WHITE)
        w2 = canvas.draw_text("ODDS ", x, TEXT_Y[1], LABEL)
        if team.playoff_pct is not None:
            w2 += canvas.draw_text(pct_label(team.playoff_pct), x + w2, TEXT_Y[1], odds_color(team.playoff_pct))
        right = x + max(w, w2)
        if team.abbr == self.highlight:  # underline your team
            canvas.fill_rect(left, 31, right - left, 1, self.assets.accent(team.abbr))
        return right
