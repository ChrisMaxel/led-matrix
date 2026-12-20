"""Latest headlines about one team (ESPN), e.g. Packers news and injury updates."""

from __future__ import annotations

from datetime import datetime, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_5X7, FONT_MEDIUM, TWO_LINES
from ...logos import draw_logo
from ...sources import espn
from ..base import Screen
from .league_assets import LeagueAssets

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
SUMMARY: Color = (190, 190, 190)

BLOCK_GAP = 14
STORY_GAP = 28

# Three lines per story: headline (with lowercase room), small author line, summary.
HEADLINE_Y = FONT_MEDIUM.top_for(1, 9)     # capitals rows 1-9, descenders 10-11
AUTHOR_Y = 13                              # 5x7 text, rows 13-19
SUMMARY_Y = FONT_MEDIUM.top_for(21, 9)     # capitals rows 21-29, descenders 30-31

# The bitmap font is ASCII; swap typographic characters for plain ones.
PLAIN = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                       "—": "-", "–": "-", "…": "...", "é": "e"})


def age_label(published: datetime, now: datetime) -> str:
    minutes = max(0, int((now - published).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes}M AGO"
    if minutes < 24 * 60:
        return f"{minutes // 60}H AGO"
    return f"{minutes // (24 * 60)}D AGO"


class TeamNewsScreen(Screen):
    refresh_interval = 900.0  # every 15 minutes

    def __init__(self, sport: str, league: str, team: str, title: str, limit: int = 6,
                 max_age_hours: float = 24):
        self.sport = sport
        self.league = league
        self.team = team.upper()
        self.title = title
        self.limit = limit
        self.max_age_hours = max_age_hours
        self.assets = LeagueAssets(sport, league)
        self.articles: list[espn.Article] | None = None

    def update_data(self) -> None:
        self.assets.load([self.team])
        team_id = self.assets.teams[self.team].id
        self.articles = espn.team_news(self.sport, self.league, self.team.lower(), team_id,
                                       self.limit, self.max_age_hours)

    # -- drawing -----------------------------------------------------------
    #
    #  [logo]  PACKERS   Packers' Micah Parsons activated, expected to ...  1H AGO
    #  [logo]  NEWS      Rob Demovsky (small)
    #                    Packers star Micah Parsons has been cleared and is set for ...

    def draw(self, canvas: Canvas) -> int:
        if self.articles is None:
            return self.draw_status(canvas, "NEWS")
        if not self.articles:
            return 0  # nothing in the last day: take no space in the ticker

        color, accent = self.assets.color(self.team), self.assets.accent(self.team)
        x = 0
        logo = self.assets.logo(self.team)
        if logo:
            x += draw_logo(canvas, logo, 0, 1) + 6
        x += max(canvas.draw_text(self.title.upper(), x, TWO_LINES[0], color),
                 canvas.draw_text("NEWS", x, TWO_LINES[1], LABEL)) + BLOCK_GAP

        now = datetime.now(timezone.utc)
        for i, article in enumerate(self.articles):
            if i:
                x += STORY_GAP
            w1 = canvas.draw_text(article.headline.translate(PLAIN), x, HEADLINE_Y, WHITE, FONT_MEDIUM)
            w1 += canvas.draw_text("  " + age_label(article.published, now), x + w1, HEADLINE_Y,
                                   accent, FONT_MEDIUM)
            w2 = canvas.draw_text(article.author.translate(PLAIN), x, AUTHOR_Y, LABEL, FONT_5X7)
            w3 = canvas.draw_text(article.summary.translate(PLAIN), x, SUMMARY_Y, SUMMARY, FONT_MEDIUM)
            x += max(w1, w2, w3)
        return x
