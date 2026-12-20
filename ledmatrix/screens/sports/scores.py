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
