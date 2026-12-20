"""College football: this week's Top 25 games with rankings, records, scores and logos.
Your own logo for a team: assets/custom-logos/college/<abbr>.png (e.g. osu.png)."""

from __future__ import annotations

from ..scores import LeagueScoresScreen


class CollegeScoresScreen(LeagueScoresScreen):
    def __init__(self, max_games: int = 12, ranked_only: bool = True):
        super().__init__("football", "college-football", ("COLLEGE", "FOOTBALL"), max_games, ranked_only,
                         custom_folder="college")
