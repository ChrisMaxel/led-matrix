"""Team colors, logos and player headshots for a league, shared by sports screens."""

from __future__ import annotations

from ...canvas import Color
from ...colors import hex_color, is_grayish, vivid
from ...logos import LOGO_SIZE, HeadshotStore, LogoStore, Pixels
from ...sources import espn

WHITE: Color = (235, 235, 235)


class LeagueAssets:
    def __init__(self, sport: str, league: str, logo_size: int = LOGO_SIZE):
        self.sport = sport
        self.league = league
        self.teams: dict[str, espn.TeamInfo] = {}
        self.logos = LogoStore(league, logo_size)
        self.headshots = HeadshotStore(league)

    def load(self, abbrs: list[str]) -> None:
        """Fetch team info (once) and make sure these teams' logos are ready.

        Call from update_data(), never from draw(): it may hit the network.
        """
        if not self.teams:
            self.teams = espn.league_teams(self.sport, self.league)
        try:
            self.logos.ensure({a: self.teams[a].logo_urls for a in abbrs if a in self.teams})
        except Exception:
            pass  # images are a nice-to-have; never let them break the scores

    def load_headshots(self, urls: dict[str, str]) -> None:
        """athlete id -> headshot URL. Same rules as load()."""
        try:
            self.headshots.ensure({pid: [url] for pid, url in urls.items() if pid and url})
        except Exception:
            pass

    def logo(self, abbr: str) -> Pixels | None:
        return self.logos.get(abbr)

    def headshot(self, athlete_id: str) -> Pixels | None:
        return self.headshots.get(athlete_id)

    def color(self, abbr: str) -> Color:
        """Primary team color, brightened for LEDs."""
        t = self.teams.get(abbr)
        return vivid(hex_color(t.primary)) if t else WHITE

    def accent(self, abbr: str) -> Color:
        """Secondary team color (e.g. Packers gold), falling back to primary."""
        t = self.teams.get(abbr)
        if not t:
            return WHITE
        alt = hex_color(t.alternate, (0, 0, 0))
        if max(alt) < 60 or is_grayish(alt):
            return self.color(abbr)
        return vivid(alt, whiten=0.1)
