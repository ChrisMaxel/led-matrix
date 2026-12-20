"""Every game in a league: live ones first, then finals, then what's coming up, with logos,
rankings, records and the TV network. Used for all NFL scores, basketball (NBA, WNBA,
men's and women's college), and college football.

    NFL     |  [MIA] @ [GB]     MIA  7-8   7   4TH 4:12  |  [IND] @ [TEN]  ...
    SCORES  |  [   ]   [  ]     GB  10-5  28   CBS       |

Hidden when the league has no games this week (basketball: today).
"""

from __future__ import annotations

from datetime import datetime

from ...canvas import Canvas, Color
from ...colors import hex_color, vivid
from ...fonts import CENTER_Y, FONT_MEDIUM, FONT_TEXT, TWO_LINES
from ...logos import ASSET_DIR, ImageStore, Pixels, custom_logo, draw_logo
from ...sources import espn
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
LOSER: Color = (120, 120, 120)
LIVE: Color = (255, 70, 70)
DIVIDER: Color = (55, 55, 65)

LOGO = 30
LOGO_Y = 1
LINE_Y = TWO_LINES
# Rank and record in the smaller font, sitting on the same baseline as the big text.
SMALL_Y = tuple(y + FONT_TEXT.cap_top + FONT_TEXT.cap_height
                - FONT_MEDIUM.cap_top - FONT_MEDIUM.cap_height for y in LINE_Y)
DIVIDER_GAP = 9


def kickoff(game: espn.ScoreGame, now: datetime) -> str:
    """Short start time: 'TONIGHT 8PM', 'FRI 12PM', 'SAT 3:30PM', 'SAT TBD'."""
    local = game.start.astimezone()
    days = (local.date() - now.date()).days
    if days == 0:
        day = "TONIGHT" if local.hour >= 17 else "TODAY"
    elif 0 < days < 7:
        day = f"{local:%a}".upper()
    else:
        day = f"{local:%b} {local.day}".upper()
    if not game.time_valid:
        return f"{day} TBD"
    hour = local.hour % 12 or 12
    minutes = f":{local:%M}" if local.minute else ""
    return f"{day} {hour}{minutes}{'AM' if local.hour < 12 else 'PM'}"


class LeagueScoresScreen(Screen):
    refresh_interval = 600.0   # every 10 min; every minute while games are live

    def __init__(self, sport: str, league: str, label: tuple[str, str], max_games: int = 16,
                 ranked_only: bool = False, live_only: bool = False, custom_folder: str = ""):
        """label: two words stacked at the start, e.g. ("NFL", "SCORES").
        ranked_only: only games with a Top 25 team (college). live_only: hide finals and
        games still to come. custom_folder: your own logos in assets/custom-logos/<folder>/."""
        self.sport, self.league = sport, league
        self.label = label
        self.name = label[0]
        self.max_games = max_games
        self.ranked_only = ranked_only
        self.live_only = live_only
        self.custom_folder = custom_folder
        self.games: list[espn.ScoreGame] | None = None
        self.logos = ImageStore(f"logos/{league}-scores", LOGO, "logo", prefer_first=True)
        self.custom: dict[str, Pixels | None] = {}

    # -- data --------------------------------------------------------------

    def update_data(self) -> None:
        games = espn.scoreboard_games(self.sport, self.league)
        if self.ranked_only:
            games = [g for g in games if g.best_rank < 99]
        if self.live_only:
            games = [g for g in games if g.state == "in"]
        order = {"in": 0, "post": 1, "pre": 2}
        games.sort(key=lambda g: (order.get(g.state, 3),
                                  g.start.timestamp() if g.state == "pre" else 0, g.best_rank))
        games = games[:self.max_games]
        for g in games:
            for team in (g.away, g.home):
                if self.custom_folder and team.id not in self.custom:
                    path = ASSET_DIR / "custom-logos" / self.custom_folder / f"{team.abbr.lower()}.png"
                    self.custom[team.id] = custom_logo(str(path), LOGO) if path.exists() else None
                if team.logo_url and not self.custom.get(team.id):
                    # Some standard logos are solid black, which LEDs can't show; ESPN's
                    # dark-background version is the fallback.
                    dark = team.logo_url.replace("/500/", "/500-dark/")
                    try:
                        self.logos.ensure({team.id: [team.logo_url, dark]})
                    except Exception:
                        pass  # a missing logo just leaves a gap
        self.games = games
        self.refresh_interval = 60.0 if any(g.state == "in" for g in games) else 600.0

    # -- drawing -----------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.games is None:
            return self.draw_status(canvas, f"{self.label[0]} SCORES")
        if not self.games:
            return 0
        x = max(canvas.draw_text(self.label[0], 0, LINE_Y[0], WHITE),
                canvas.draw_text(self.label[1], 0, LINE_Y[1], LABEL))
        now = datetime.now().astimezone()
        for game in self.games:
            x = self._draw_game(canvas, game, self._divider(canvas, x), now)
        return x

    @staticmethod
    def _divider(canvas: Canvas, x: int) -> int:
        x += DIVIDER_GAP
        for y in range(2, canvas.height - 2):
            canvas.set_pixel(x, y, DIVIDER)
        return x + 1 + DIVIDER_GAP

    def _draw_game(self, canvas: Canvas, game: espn.ScoreGame, left: int, now: datetime) -> int:
        teams = (game.away, game.home)
        x = left
        logos: list[Pixels | None] = [self.custom.get(t.id) or self.logos.get(t.id) for t in teams]
        if any(logos):
            if logos[0]:
                draw_logo(canvas, logos[0], x, LOGO_Y)
            x += LOGO + 6
            x += canvas.draw_text("@", x, CENTER_Y, LABEL) + 6
            if logos[1]:
                draw_logo(canvas, logos[1], x, LOGO_Y)
            x += LOGO + 8

        ranks = [str(t.rank) if t.rank else "" for t in teams]
        rank_w = max(FONT_MEDIUM.text_width(r) for r in ranks)
        for r, y in zip(ranks, SMALL_Y):
            canvas.draw_text(r, x + rank_w - FONT_MEDIUM.text_width(r), y, LABEL, FONT_MEDIUM)
        x += rank_w + (4 if rank_w else 0)
        x += max(canvas.draw_text(t.abbr, x, y, self._color(t)) for t, y in zip(teams, LINE_Y)) + 4
        x += max(canvas.draw_text(t.record, x, y, LABEL, FONT_MEDIUM) for t, y in zip(teams, SMALL_Y))

        if game.state != "pre":
            x += 6
            score_w = max(FONT_TEXT.text_width(t.score) for t in teams)
            for t, y in zip(teams, LINE_Y):
                color = LOSER if game.state == "post" and not t.winner else WHITE
                canvas.draw_text(t.score, x + score_w - FONT_TEXT.text_width(t.score), y, color)
            x += score_w

        x += 8
        if game.state == "pre":
            top, top_color = kickoff(game, now), WHITE
        elif game.state == "in":
            top, top_color = game.detail.upper(), LIVE
        else:
            top, top_color = game.detail.upper(), LABEL
        bottom = game.broadcast.upper() if game.state != "post" else ""
        return x + max(canvas.draw_text(top, x, LINE_Y[0], top_color),
                       canvas.draw_text(bottom, x, LINE_Y[1], LABEL))

    @staticmethod
    def _color(team: espn.ScoreTeam) -> Color:
        return vivid(hex_color(team.color, (200, 200, 200)))


BASKETBALL_LEAGUES = {
    "nba": ("nba", ("NBA", "SCORES")),
    "wnba": ("wnba", ("WNBA", "SCORES")),
    "college_men": ("mens-college-basketball", ("COLLEGE", "HOOPS")),
    "college_women": ("womens-college-basketball", ("WOMEN'S", "COLLEGE")),
}


# -- football: every game, live ones with the drive on a mini field ------------------------

GRASS: Color = (0, 55, 14)
YARD_LINE: Color = (0, 95, 28)
MIDFIELD: Color = (0, 130, 40)
RED_ZONE: Color = (70, 8, 8)
SCRIMMAGE: Color = (60, 130, 255)
FIRST_DOWN: Color = (255, 220, 0)
BALL: Color = (200, 110, 40)
AMBER: Color = (255, 170, 40)
END_ZONE = 6                     # pixels per end zone; the field is 1 pixel per yard
SMALL_LOGO = 12


def _dim(color: Color, k: float) -> Color:
    return tuple(round(c * k) for c in color)  # type: ignore[return-value]


class FootballScoresScreen(Screen):
    """Every NFL game this week. Live games show the drive on a mini field (the offense
    always heads right): where it started, where the ball is, the line to gain, plus
    down and distance, the drive so far and who's likely to win. Other games are two
    short lines: the teams and scores, then FINAL or the kickoff time.

        NFL     | [MIA]MIA 7 ▸[GB]GB 28   Q4 3:24 | [IND] IND 14   FINAL
        SCORES  | [===field====]  3RD & 7        | [TEN] TEN 20
                | 8 PLAYS 61 YDS 4:12   GB 92%    |
    """

    refresh_interval = 600.0

    def __init__(self, max_games: int = 16, live_only: bool = False, league: str = "nfl",
                 label: tuple[str, str] = ("NFL", "SCORES")):
        from .league_assets import LeagueAssets

        self.league = league
        self.label = label
        self.name = label[0]
        self.max_games = max_games
        self.live_only = live_only
        self.games: list[tuple[espn.ScoreGame, espn.LiveGame]] | None = None
        self.assets = LeagueAssets("football", league, logo_size=SMALL_LOGO)

    def update_data(self) -> None:
        pairs = espn.scoreboard_full("football", self.league)
        if self.live_only:
            pairs = [p for p in pairs if p[0].state == "in"]
        order = {"in": 0, "post": 1, "pre": 2}
        pairs.sort(key=lambda p: (order.get(p[0].state, 3), p[0].start.timestamp() if p[0].state == "pre" else 0))
        pairs = pairs[:self.max_games]
        self.assets.load([t.abbr for g, _ in pairs for t in (g.away, g.home)])
        self.games = pairs
        self.refresh_interval = 30.0 if any(g.state == "in" for g, _ in pairs) else 600.0

    # -- drawing ---------------------------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.games is None:
            return self.draw_status(canvas, f"{self.label[0]} SCORES")
        if not self.games:
            return 0
        x = max(canvas.draw_text(self.label[0], 0, LINE_Y[0], WHITE),
                canvas.draw_text(self.label[1], 0, LINE_Y[1], LABEL))
        now = datetime.now().astimezone()
        for game, live in self.games:
            x = LeagueScoresScreen._divider(canvas, x)
            if game.state == "in":
                x = self._live(canvas, x, game, live)
            else:
                x = self._short(canvas, x, game, now)
        return x

    def _live(self, canvas: Canvas, left: int, g: espn.ScoreGame, live: espn.LiveGame) -> int:
        from ...fonts import FONT_3X5, FONT_5X7

        # Row 1: [logo] MIA 7  ▸[logo] GB 28   Q4 3:24
        x = left
        for team in (g.away, g.home):
            logo = self.assets.logo(team.abbr)
            if logo:
                draw_logo(canvas, logo, x, 0)
                x += SMALL_LOGO + 2
            x += canvas.draw_text(team.abbr, x, 3, self.assets.color(team.abbr), FONT_5X7) + 3
            x += canvas.draw_text(team.score, x, 3, WHITE, FONT_5X7)
            if live.possession == team.abbr:                     # who has the ball
                for dy in range(3):
                    canvas.set_pixel(x + 2, 5 + dy, AMBER)
                canvas.set_pixel(x + 3, 6, AMBER)
            x += 8
        quarter = f"Q{live.period}" if live.period <= 4 else "OT"
        clock = f"{quarter} {live.clock}" if live.clock and "end" not in live.detail.lower() else live.detail.upper()
        x += canvas.draw_text(clock.upper(), x, 3, LIVE, FONT_5X7)
        w1 = x - left

        # Row 2: the field, then down & distance
        offense = live.possession
        defense = g.home.abbr if offense == g.away.abbr else g.away.abbr
        fw = 0
        if offense:
            fw = self._field(canvas, left, 13, live, self.assets.color(offense), self.assets.color(defense))
            down = (live.down_text or "").upper()
            fw += 5 + canvas.draw_text(down, left + fw + 5, 14, (255, 80, 80) if live.red_zone else AMBER, FONT_5X7)

        # Row 3: the drive so far, and the win probability
        drive = live.drive_text.upper().replace(",", "").replace("YARDS", "YDS").replace("YARD", "YD")
        x = left + canvas.draw_text(drive, left, 25, LABEL, FONT_3X5)
        if live.home_win is not None:
            fav, pct = (g.home, live.home_win) if live.home_win >= 0.5 else (g.away, 1 - live.home_win)
            x += 6 if drive else 0
            x += canvas.draw_text(f"{fav.abbr} {round(pct * 100)}%", x, 25, self.assets.color(fav.abbr), FONT_3X5)
        return left + max(w1, fw, x - left)

    def _field(self, canvas: Canvas, x0: int, y0: int, live: espn.LiveGame, off_color: Color,
               def_color: Color, h: int = 9) -> int:
        """The field, 1 pixel per yard, offense heading right. Returns its width."""
        canvas.fill_rect(x0, y0, END_ZONE, h, _dim(off_color, 0.45))
        canvas.fill_rect(x0 + END_ZONE, y0, 100, h, GRASS)
        canvas.fill_rect(x0 + END_ZONE + 100, y0, END_ZONE, h, _dim(def_color, 0.45))
        if live.red_zone:
            canvas.fill_rect(x0 + END_ZONE + 80, y0, 20, h, RED_ZONE)
        for yd in range(10, 100, 10):
            color = MIDFIELD if yd == 50 else YARD_LINE
            for y in range(y0, y0 + h):
                canvas.set_pixel(x0 + END_ZONE + yd, y, color)
        ball = x0 + END_ZONE + 100 - max(0, min(100, live.yards_to_goal))
        mid = y0 + h // 2
        if live.drive_start is not None and live.drive_start > live.yards_to_goal:   # the drive so far
            start = x0 + END_ZONE + 100 - live.drive_start
            canvas.fill_rect(start, mid - 1, ball - start, 3, _dim(off_color, 0.9))
            for y in range(y0 + 1, y0 + h - 1):
                canvas.set_pixel(start, y, (200, 200, 200))
        if 0 < live.distance and live.yards_to_goal - live.distance > 0:              # line to gain
            for y in range(y0, y0 + h):
                canvas.set_pixel(ball + live.distance, y, FIRST_DOWN)
        for y in range(y0, y0 + h):                                                    # line of scrimmage
            canvas.set_pixel(ball, y, SCRIMMAGE)
        canvas.fill_rect(ball - 1, mid - 1, 3, 3, BALL)
        canvas.set_pixel(ball, mid - 1, WHITE)
        return 100 + 2 * END_ZONE

    def _short(self, canvas: Canvas, left: int, g: espn.ScoreGame, now: datetime) -> int:
        """[logo] MIA 7   FINAL   /   [logo] GB 28   (or the kickoff time and TV)."""
        x = left
        teams = (g.away, g.home)
        ys = (1, 17)
        for team, y in zip(teams, ys):
            logo = self.assets.logo(team.abbr)
            if logo:
                draw_logo(canvas, logo, x, y + 1)
        x += SMALL_LOGO + 4
        name_w = max(canvas.draw_text(t.abbr, x, LINE_Y[i], self.assets.color(t.abbr) if g.state != "post" or t.winner
                                      else LOSER, FONT_MEDIUM) for i, t in enumerate(teams))
        x += name_w + 5
        if g.state == "post":
            score_w = max(FONT_MEDIUM.text_width(t.score) for t in teams)
            for i, t in enumerate(teams):
                canvas.draw_text(t.score, x + score_w - FONT_MEDIUM.text_width(t.score), LINE_Y[i],
                                 WHITE if t.winner else LOSER, FONT_MEDIUM)
            x += score_w + 7
            top, bottom = g.detail.upper(), ""
        else:
            top, bottom = kickoff(g, now), g.broadcast.upper()
        return x + max(canvas.draw_text(top, x, LINE_Y[0], LABEL if g.state == "post" else WHITE, FONT_MEDIUM),
                       canvas.draw_text(bottom, x, LINE_Y[1], LABEL, FONT_MEDIUM))
