"""Follow one team: record, last (or live) game score, top performers, and the next game.

Works for any ESPN league (Packers, Brewers, ...). Stat leaders and the betting /
injury preview are football extras and can be turned off.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from ...alerts import Alert
from ...canvas import Canvas, Color
from ...fonts import CENTER_Y, FONT_MEDIUM, FONT_TEXT, THREE_LINES, TWO_LINES
from ...logos import draw_logo
from ...sources import espn
from ..base import Screen
from .league_assets import LeagueAssets

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
WIN: Color = (60, 220, 90)
LOSS: Color = (255, 70, 70)
LIVE: Color = (255, 70, 70)

# Two lines, 16 pixels each, with text centered in each. Logos and headshots are
# full height (30x30) and act as an "intro" before the details.
TEXT_Y = TWO_LINES   # text centered in each line
IMAGE_Y = 1          # 30x30 logos and headshots, rows 1-30
MATCHUP_Y = CENTER_Y # "@" / "VS" between the two intro logos, vertically centered
BAR_Y, BAR_H = 19, 10  # win-probability bar, level with the bottom line's capitals
BLOCK_GAP = 14       # between blocks (intro, score, each player)
SECTION_GAP = 28     # between the last game and the next game

# Which stat leaders to show, and how to label their yards.
FOOTBALL_LEADERS = {"passingYards": "PASS", "rushingYards": "RUSH", "receivingYards": "REC"}


def format_leader(leader: espn.Leader) -> str:
    """'17/27, 220 YDS, 1 TD, 1 INT' -> '220 PASS YDS 1 TD'."""
    kind = FOOTBALL_LEADERS.get(leader.category, "")
    yds = re.search(r"(-?\d+) YDS", leader.stat)
    tds = re.search(r"(\d+) TD", leader.stat)
    if not yds:
        return leader.stat.replace(",", "")
    text = f"{yds.group(1)} {kind} YDS"
    if tds and tds.group(1) != "0":
        text += f" {tds.group(1)} TD"
    return text


def format_when(game: espn.Game, now: datetime) -> str:
    """'TONIGHT 8:00 PM', 'TOMORROW 1:00 PM', 'SUN DEC 6 1:00 PM', 'SUN JAN 10 TIME TBD'."""
    local = game.start.astimezone()
    days = (local.date() - now.date()).days
    if days == 0:
        day = "TONIGHT" if local.hour >= 17 else "TODAY"
    elif days == 1:
        day = "TOMORROW"
    else:
        day = f"{local:%a %b} {local.day}".upper()
    if not game.time_valid:
        return f"{day} TIME TBD"
    return f"{day} {local.hour % 12 or 12}:{local:%M} {'AM' if local.hour < 12 else 'PM'}"


INJURY_CODES = {"Out": ("OUT", (255, 70, 70)), "Doubtful": ("D", (255, 140, 0)),
                "Questionable": ("Q", (255, 210, 0))}
MAX_INJURIES = 6     # per team


@dataclass
class TeamData:
    last: espn.Game | None        # live game if one is on, else most recent final
    leaders: list[espn.Leader]
    next: espn.Game | None
    preview: espn.Preview | None = None   # win probability, odds, injuries for the next game
    record: str = ""                      # season record, e.g. "103-59"
    standing: str = ""                    # e.g. "1st in NL Cent"


class TeamScreen(Screen):
    refresh_interval = 300.0  # every 5 min; every 30 s while a game is live

    def __init__(self, sport: str, league: str, team: str, name: str = "",
                 leaders: bool = True, preview: bool = True, record: bool = False):
        """name: shown on the record card (e.g. "BREWERS").
        leaders / preview: football extras (top performers; odds, injuries).
        record: start with a [logo] NAME / W-L / standing card."""
        self.sport = sport
        self.league = league
        self.team = team
        self.name = name or team.upper()
        self.show_leaders = leaders
        self.show_preview = preview
        self.show_record = record
        self.data: TeamData | None = None
        self.assets = LeagueAssets(sport, league)

    # -- data --------------------------------------------------------------

    def update_data(self) -> None:
        season = espn.team_season(self.sport, self.league, self.team)
        games = season.games
        live = next((g for g in games if g.state == "in"), None)
        finals = [g for g in games if g.state == "post"]
        last = live or (finals[-1] if finals else None)
        upcoming = next((g for g in games if g.state == "pre"), None)

        leaders = []
        if last:
            summary_game, all_leaders = espn.game_summary(
                self.sport, self.league, last.id, last.us.abbr)
            if summary_game:
                # Fresher score/status (especially live), plus the series in baseball.
                if not summary_game.note:
                    summary_game.note = last.note
                last = summary_game
            if self.show_leaders:
                leaders = [l for l in all_leaders if l.category in FOOTBALL_LEADERS]

        games_shown = [g for g in (last, upcoming) if g]
        abbrs = [s.abbr for g in games_shown for s in (g.us, g.them)]
        self.assets.load(abbrs + ([self.team.upper()] if self.show_record else []))
        self.assets.load_headshots({l.athlete_id: l.headshot_url for l in leaders})
        preview = None
        if upcoming and self.show_preview:
            try:
                preview = espn.game_preview(self.sport, self.league, upcoming.id)
            except Exception:
                preview = None  # extras are optional; the score and schedule still show
        previous = self.data.last if self.data else None
        self.data = TeamData(last, leaders, upcoming, preview, season.record, season.standing)
        if live and last and previous and previous.id == last.id:
            gained = _points(last.us.score) - _points(previous.us.score)
            if gained > 0:
                self.pending_alert = self._score_alert(last, gained)

        soon = upcoming and upcoming.start - datetime.now(upcoming.start.tzinfo) < timedelta(minutes=10)
        self.refresh_interval = 30.0 if (live or soon) else 300.0

    def _score_alert(self, game: espn.Game, gained: int) -> Alert | None:
        """'TOUCHDOWN!' in team colors with the score, when our score goes up."""
        play = game.last_score if game.last_score_team == game.us.abbr else ""
        title = _score_title(self.sport, play, gained)
        if title is None:
            return None
        color = self.assets.color(game.us.abbr)
        return Alert(
            title=title,
            subtitle=f"{game.us.name.upper()} {game.us.score}   {game.them.name.upper()} {game.them.score}",
            colors=(_dim(color, 0.55), (0, 0, 0)),
            text_color=self.assets.accent(game.us.abbr),
            seconds=8.0,
            logo=self.assets.logo(game.us.abbr),
        )

    # -- drawing -----------------------------------------------------------
    #
    #  [GB] VS [MIN]   GB   10  FINAL   [face] LOVE QB           ...   [GB] @ [LAR]   NEXT  @ RAMS
    #  [GB] VS [MIN]   MIN  30  LOSS    [face] 220 PASS YDS 1 TD ...   [GB] @ [LAR]   TONIGHT 8:00 PM  NETFLIX
    #
    #  ...then for the next game:
    #  GB 33%     67% LAR    LINE LAR -2.5  O/U 43.5    INJURY   GB   ZEITLER G Q  RHYAN G Q ...
    #  [====|==========]     ML GB +117  LAR -138       REPORT   LAR  SHELTON C OUT  AVILA G OUT

    def draw(self, canvas: Canvas) -> int:
        data = self.data
        if data is None:
            return self.draw_status(canvas, "SCORES")

        x = 0
        if self.show_record and data.record:
            x = self._draw_record(canvas, data) + BLOCK_GAP
        if data.last:
            x = self._draw_last(canvas, data.last, data.leaders, x) + SECTION_GAP
        if data.next:
            x = self._draw_next(canvas, data.next, x)
            if data.preview:
                x = self._draw_preview(canvas, data.next, data.preview, x)
        elif not data.last:
            x = canvas.draw_text("NO GAMES SCHEDULED", 0, TEXT_Y[0], LABEL)
        return x

    def _draw_record(self, canvas: Canvas, data: TeamData) -> int:
        """[logo]  BREWERS
           [logo]  103-59
           [logo]  1ST IN NL CENT"""
        abbr = self.team.upper()
        x = 0
        logo = self.assets.logo(abbr)
        if logo:
            x += draw_logo(canvas, logo, 0, IMAGE_Y) + 5
        return x + max(
            canvas.draw_text(self.name.upper(), x, THREE_LINES[0], self.assets.color(abbr), FONT_MEDIUM),
            canvas.draw_text(data.record, x, THREE_LINES[1], WHITE, FONT_MEDIUM),
            canvas.draw_text(data.standing.upper(), x, THREE_LINES[2], LABEL, FONT_MEDIUM),
        )

    def _draw_matchup(self, canvas: Canvas, game: espn.Game, left: int) -> int:
        """Intro: [our logo] VS/@ [their logo], full height. Returns the right edge."""
        logos = [self.assets.logo(game.us.abbr), self.assets.logo(game.them.abbr)]
        if not all(logos):
            return left  # no logos available: skip the intro
        x = left + draw_logo(canvas, logos[0], left, IMAGE_Y) + 6
        x += canvas.draw_text("@" if game.us.home_away == "away" else "VS", x, MATCHUP_Y, LABEL) + 6
        return x + draw_logo(canvas, logos[1], x, IMAGE_Y)

    def _draw_last(self, canvas: Canvas, game: espn.Game, leaders: list[espn.Leader], left: int = 0) -> int:
        x = self._draw_matchup(canvas, game, left)
        if x > left:
            x += BLOCK_GAP

        x = self._draw_score(canvas, game, x)

        # Series (baseball): "WORLD SERIES - GAME 5" or "SERIES" over "MIL LEADS SERIES 2-1".
        if game.series or game.note:
            x += 12
            x += max(canvas.draw_text((game.note or "SERIES").upper(), x, TEXT_Y[0], LABEL),
                     canvas.draw_text(game.series.upper(), x, TEXT_Y[1], WHITE))

        # Top performers: [headshot] NAME POS / stat line.
        accent = self.assets.accent(game.us.abbr)
        for leader in leaders:
            x += BLOCK_GAP
            face = self.assets.headshot(leader.athlete_id)
            if face:
                x += draw_logo(canvas, face, x, IMAGE_Y) + 4
            w = canvas.draw_text(leader.name.upper(), x, TEXT_Y[0], accent)
            if leader.position:
                w += canvas.draw_text(" " + leader.position, x + w, TEXT_Y[0], LABEL)
            x += max(w, canvas.draw_text(format_leader(leader), x, TEXT_Y[1], WHITE))
        return x

    def _draw_score(self, canvas: Canvas, game: espn.Game, x: int) -> int:
        """TEAM score over TEAM score, then FINAL / LOSS or 3RD 5:12 / LIVE. Returns the right edge."""
        live = game.state == "in"
        sides = ((game.us, 0), (game.them, 1))
        names_w = max(canvas.draw_text(side.abbr, x, TEXT_Y[line], self.assets.color(side.abbr))
                      for side, line in sides)

        score_x = x + names_w + 6
        score_w = max(FONT_TEXT.text_width(side.score) for side, _ in sides)
        for side, line in sides:
            canvas.draw_text(side.score, score_x + score_w - FONT_TEXT.text_width(side.score),
                             TEXT_Y[line], WHITE)

        # Status over result: FINAL / LOSS, or 3RD 5:12 / LIVE.
        x = score_x + score_w + 10
        if live:
            bottom, bottom_color, top_color = "LIVE", LIVE, LIVE
        else:
            if game.us.winner:
                bottom, bottom_color = "WIN", WIN
            elif game.them.winner:
                bottom, bottom_color = "LOSS", LOSS
            else:
                bottom, bottom_color = "TIE", LABEL
            top_color = LABEL
        x += max(canvas.draw_text(game.detail.upper(), x, TEXT_Y[0], top_color),
                 canvas.draw_text(bottom, x, TEXT_Y[1], bottom_color))
        return x

    def _draw_next(self, canvas: Canvas, game: espn.Game, left: int) -> int:
        x = self._draw_matchup(canvas, game, left)
        if x > left:
            x += BLOCK_GAP

        # NEXT  @ RAMS
        w = canvas.draw_text("NEXT  ", x, TEXT_Y[0], LABEL)
        w += canvas.draw_text("@ " if game.us.home_away == "away" else "VS ", x + w, TEXT_Y[0], LABEL)
        w += canvas.draw_text(game.them.name.upper(), x + w, TEXT_Y[0], self.assets.color(game.them.abbr))

        # TONIGHT 8:00 PM  NETFLIX
        w2 = canvas.draw_text(format_when(game, datetime.now().astimezone()), x, TEXT_Y[1], WHITE)
        if game.broadcast:
            w2 += canvas.draw_text("  " + game.broadcast.upper(), x + w2, TEXT_Y[1], LABEL)
        return x + max(w, w2)

    def _draw_preview(self, canvas: Canvas, game: espn.Game, p: espn.Preview, left: int) -> int:
        """Win probability, betting line, and both teams' injury reports."""
        x = left
        us, them = game.us.abbr, game.them.abbr

        # Win probability: "GB 33%   67% LAR" over a two-color bar.
        if us in p.win_prob and them in p.win_prob:
            x += BLOCK_GAP
            left_txt = f"{us} {round(p.win_prob[us])}%"
            right_txt = f"{round(p.win_prob[them])}% {them}"
            bar_w = max(96, FONT_TEXT.text_width(left_txt) + FONT_TEXT.text_width(right_txt) + 24)
            canvas.draw_text(left_txt, x, TEXT_Y[0], self.assets.color(us))
            canvas.draw_text(right_txt, x + bar_w - FONT_TEXT.text_width(right_txt), TEXT_Y[0],
                             self.assets.color(them))
            split = round(bar_w * p.win_prob[us] / (p.win_prob[us] + p.win_prob[them]))
            canvas.fill_rect(x, BAR_Y, split, BAR_H, self.assets.color(us))
            canvas.fill_rect(x + split + 1, BAR_Y, bar_w - split - 1, BAR_H, self.assets.color(them))
            x += bar_w

        # Betting line: spread + over/under, then moneylines.
        if p.odds:
            x += BLOCK_GAP
            w = canvas.draw_text("LINE ", x, TEXT_Y[0], LABEL)
            w += canvas.draw_text(p.odds.details.upper(), x + w, TEXT_Y[0], WHITE)
            if p.odds.over_under:
                w += canvas.draw_text("  O/U ", x + w, TEXT_Y[0], LABEL)
                w += canvas.draw_text(f"{p.odds.over_under:g}", x + w, TEXT_Y[0], WHITE)
            w2 = canvas.draw_text("ML", x, TEXT_Y[1], LABEL)
            for abbr in (us, them):
                if abbr in p.odds.moneyline:
                    ml = p.odds.moneyline[abbr]
                    w2 += canvas.draw_text(f" {abbr} ", x + w2, TEXT_Y[1], self.assets.color(abbr))
                    w2 += canvas.draw_text(f"{ml:+d}", x + w2, TEXT_Y[1], WHITE)
            x += max(w, w2)

        # Injury report: one line per team, worst status first.
        if p.injuries:
            x += BLOCK_GAP
            x += max(canvas.draw_text("INJURY", x, TEXT_Y[0], LABEL),
                     canvas.draw_text("REPORT", x, TEXT_Y[1], LABEL)) + 8
            abbr_w = max(FONT_TEXT.text_width(us), FONT_TEXT.text_width(them)) + 6
            widths = []
            for abbr, line in ((us, 0), (them, 1)):
                canvas.draw_text(abbr, x, TEXT_Y[line], self.assets.color(abbr))
                w = abbr_w
                injuries = p.injuries.get(abbr, [])
                if not injuries:
                    w += canvas.draw_text("NONE", x + w, TEXT_Y[line], LABEL)
                for inj in injuries[:MAX_INJURIES]:
                    code, color = INJURY_CODES[inj.status]
                    w += canvas.draw_text(inj.name.upper() + " ", x + w, TEXT_Y[line], WHITE)
                    if inj.position:
                        w += canvas.draw_text(inj.position + " ", x + w, TEXT_Y[line], LABEL)
                    w += canvas.draw_text(code, x + w, TEXT_Y[line], color) + 8
                widths.append(w)
            x += max(widths)
        return x


def _points(score: str) -> int:
    try:
        return int(score)
    except (TypeError, ValueError):
        return 0


def _dim(color: Color, k: float) -> Color:
    return tuple(round(c * k) for c in color)  # type: ignore[return-value]


def _score_title(sport: str, play: str, gained: int) -> str | None:
    """What to flash for a score. None = don't flash (e.g. an extra point)."""
    play = play.lower()
    if sport == "football":
        # Go by the points: the touchdown's play text also mentions the kick, so an
        # extra point counted in a later update must not flash TOUCHDOWN again.
        if gained >= 6:
            return "TOUCHDOWN!"
        if gained >= 3:
            return "FIELD GOAL!"
        if gained == 2 and "safety" in play:
            return "SAFETY!"
        return None          # extra point or two-point try
    if sport == "baseball":
        if "grand slam" in play:
            return "GRAND SLAM!"
        if "homer" in play or "home run" in play:
            return "HOME RUN!"
        return "RUN SCORES!" if gained == 1 else f"{gained} RUNS SCORE!"
    return "SCORE!"


class LiveScoreScreen(Screen):
    """A compact live score that shows between every other screen while the team's
    game is on: [logo] GB 14 / MIN 7  3RD 5:12 / LIVE. Uses the TeamScreen's data."""

    interleave = True

    def __init__(self, team: TeamScreen):
        self.team = team

    def content_version(self):
        return self.team.content_version()

    def draw(self, canvas: Canvas) -> int:
        data = self.team.data
        game = data.last if data else None
        if game is None or game.state != "in":
            return 0
        x = 0
        logo = self.team.assets.logo(game.us.abbr)
        if logo:
            x = draw_logo(canvas, logo, 0, IMAGE_Y) + 6
        return self.team._draw_score(canvas, game, x)
