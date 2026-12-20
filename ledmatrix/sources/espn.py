"""ESPN's public site API (unofficial, no key required).

Works for any ESPN-covered league: sport/league pairs like football/nfl,
basketball/nba, baseball/mlb, hockey/nhl, football/college-football.
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

BASE = "https://site.api.espn.com/apis/site/v2/sports"


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=15) as resp:
        return json.load(resp)


@dataclass
class Side:
    abbr: str
    name: str            # short name, e.g. "Rams"
    home_away: str       # "home" or "away"
    score: str = ""
    winner: bool = False


@dataclass
class Game:
    id: str
    start: datetime      # timezone-aware
    time_valid: bool     # False when the kickoff time is still TBD
    state: str           # "pre", "in" or "post"
    detail: str          # e.g. "Final", "Final/OT", "3rd 5:12"
    us: Side
    them: Side
    broadcast: str = ""
    note: str = ""       # e.g. "World Series - Game 5"
    series: str = ""     # e.g. "MIL leads series 2-1" (baseball)
    last_score: str = ""       # the latest scoring play, e.g. "Rushing Touchdown: Jacobs 2 Yd Run"
    last_score_team: str = ""  # abbreviation of the team that scored it


@dataclass
class Leader:
    category: str        # e.g. "passingYards"
    name: str            # last name, e.g. "Love"
    stat: str            # ESPN display value, e.g. "17/27, 220 YDS, 1 TD, 1 INT"
    position: str = ""   # e.g. "QB"
    athlete_id: str = ""
    headshot_url: str = ""


@dataclass
class TeamInfo:
    primary: str = ""      # hex color, e.g. "204e32"
    alternate: str = ""
    logo_urls: tuple[str, ...] = ()  # dark-background variant first, then the default
    id: str = ""                     # ESPN team id, e.g. "9" for Green Bay


def _score(raw) -> str:
    if isinstance(raw, dict):
        return raw.get("displayValue", "")
    return str(raw) if raw is not None else ""


def _parse_game(event: dict, team_abbr: str) -> Game:
    comp = event["competitions"][0]
    sides = []
    for c in comp["competitors"]:
        t = c["team"]
        sides.append(Side(
            abbr=t["abbreviation"],
            name=t.get("shortDisplayName") or t.get("nickname") or t.get("name", ""),
            home_away=c.get("homeAway", ""),
            score=_score(c.get("score")),
            winner=bool(c.get("winner")),
        ))
    us = next(s for s in sides if s.abbr.lower() == team_abbr.lower())
    them = next(s for s in sides if s is not us)
    status = comp.get("status") or event.get("status", {})
    broadcasts = comp.get("broadcasts") or []
    network = ""
    if broadcasts:
        b = broadcasts[0]
        network = (b.get("media") or {}).get("shortName") or ", ".join(b.get("names", []))
    notes = comp.get("notes") or []
    series = comp.get("series") or {}
    if isinstance(series, list):  # game summaries list several; "current" is this one
        series = next((x for x in series if x.get("type") == "current"), series[0] if series else {})
    return Game(
        id=event["id"],
        start=datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
        time_valid=bool(event.get("timeValid", comp.get("timeValid", True))),
        state=status.get("type", {}).get("state", "pre"),
        detail=status.get("type", {}).get("shortDetail", ""),
        us=us,
        them=them,
        broadcast=network,
        note=notes[0].get("headline", "") if notes else "",
        series=series.get("summary", ""),
    )


@dataclass
class TeamSeason:
    games: list[Game]    # oldest first
    record: str          # e.g. "103-59"
    standing: str        # e.g. "1st in NL Cent"


def team_season(sport: str, league: str, team: str) -> TeamSeason:
    """A team's regular season + postseason games, record and standing.

    In the off-season ESPN's default schedule is next season's (all unplayed),
    so the season that just ended is fetched too, for the last game and record.
    """
    games: dict[str, Game] = {}
    record = standing = ""
    seasons: list[int | None] = [None]  # None = ESPN's default season
    for season in seasons:
        for season_type in (2, 3):  # regular season, postseason
            url = f"{BASE}/{sport}/{league}/teams/{team}/schedule?seasontype={season_type}"
            if season:
                url += f"&season={season}"
            try:
                data = _get(url)
            except Exception:
                if season is None and season_type == 2:
                    raise
                continue  # postseason schedule may not exist yet
            if season is None and season_type == 2:
                current = (data.get("season") or {}).get("year")
                requested = (data.get("requestedSeason") or {}).get("year")
                if current and requested and current != requested:
                    seasons.append(current)
            t = data.get("team", {})
            record = record or t.get("recordSummary", "")
            standing = standing or t.get("standingSummary", "")
            for event in data.get("events", []):
                g = _parse_game(event, t["abbreviation"])
                games[g.id] = g
    return TeamSeason(sorted(games.values(), key=lambda g: g.start), record, standing)


def team_schedule(sport: str, league: str, team: str) -> list[Game]:
    """Regular season + postseason games for a team, oldest first."""
    return team_season(sport, league, team).games


def game_summary(sport: str, league: str, event_id: str, team_abbr: str) -> tuple[Game | None, list[Leader]]:
    """Live/final score and our team's stat leaders for one game."""
    data = _get(f"{BASE}/{sport}/{league}/summary?event={event_id}")

    game = None
    header = data.get("header", {})
    if header.get("competitions"):
        event = {"id": event_id, "date": header["competitions"][0].get("date", ""),
                 "competitions": header["competitions"]}
        try:
            game = _parse_game(event, team_abbr)
        except (KeyError, StopIteration, ValueError):
            game = None

    # The latest scoring play: football lists them under "scoringPlays"; baseball
    # marks them in "plays".
    if game:
        plays = data.get("scoringPlays") or [p for p in data.get("plays", []) if p.get("scoringPlay")]
        if plays:
            play = plays[-1]
            ids = {str(c.get("id")): c.get("team", {}).get("abbreviation", "")
                   for c in header["competitions"][0].get("competitors", [])}
            team = play.get("team") or {}
            game.last_score = f"{(play.get('type') or {}).get('text', '')}: {play.get('text', '')}"
            game.last_score_team = team.get("abbreviation") or ids.get(str(team.get("id")), "")

    leaders = []
    for team in data.get("leaders", []):
        if team.get("team", {}).get("abbreviation", "").lower() != team_abbr.lower():
            continue
        for cat in team.get("leaders", []):
            if not cat.get("leaders"):
                continue
            top = cat["leaders"][0]
            athlete = top.get("athlete", {})
            name = athlete.get("lastName") or re.sub(r"^\w+\.\s*", "", athlete.get("shortName", ""))
            leaders.append(Leader(
                category=cat.get("name", ""),
                name=name,
                stat=top.get("displayValue", ""),
                position=(athlete.get("position") or {}).get("abbreviation", ""),
                athlete_id=str(athlete.get("id", "")),
                headshot_url=(athlete.get("headshot") or {}).get("href", ""),
            ))
    return game, leaders


@dataclass
class LiveGame:
    """A game on the league scoreboard, with the current down-and-distance situation."""
    id: str
    state: str               # "pre", "in" or "post"
    period: int
    clock: str               # e.g. "3:15"
    away: Side
    home: Side
    possession: str = ""     # abbreviation of the team with the ball
    down_text: str = ""      # e.g. "1st & 10"
    yards_to_goal: int = 0   # how far the offense is from the end zone
    distance: int = 0        # yards needed for a first down
    red_zone: bool = False
    detail: str = ""         # e.g. "Final", "3rd 5:12", "Sun 12:00 PM"
    start: datetime | None = None
    timeouts: dict[str, int] = field(default_factory=dict)   # abbreviation -> timeouts left
    ball_on: str = ""        # e.g. "GB 35"
    last_play: str = ""
    drive_start: int | None = None   # yards to go when this drive started (with yards_to_goal: progress)
    drive_text: str = ""     # e.g. "12 plays, 31 yards, 4:06"
    home_win: float | None = None    # chance the home team wins, 0-1


def _yards_to_goal(possession_text: str, offense: str) -> int | None:
    """'KC 18' with SEA on offense -> 18; 'SEA 30' with SEA on offense -> 70."""
    m = re.match(r"^\s*([A-Z]+)?\s*(\d+)\s*$", possession_text or "")
    if not m:
        return None
    side, yard = m.group(1), int(m.group(2))
    if side is None or yard == 50:
        return 50
    return 100 - yard if side == offense else yard


def _live_game(event: dict) -> LiveGame | None:
    """One scoreboard event -> a LiveGame (the situation on the field), or None."""
    comp = event["competitions"][0]
    by_id, sides = {}, {}
    for c in comp["competitors"]:
        t = c["team"]
        side = Side(t["abbreviation"], t.get("shortDisplayName", ""), c.get("homeAway", ""),
                    _score(c.get("score")), bool(c.get("winner")))
        by_id[str(t.get("id", c.get("id")))] = side
        sides[side.home_away] = side
    if "home" not in sides or "away" not in sides:
        return None
    status = comp.get("status") or event.get("status", {})
    sit = comp.get("situation") or {}
    offense = by_id.get(str(sit.get("possession", "")))
    ytg = _yards_to_goal(sit.get("possessionText", ""), offense.abbr if offense else "")
    timeouts = {}
    for side in ("home", "away"):
        left = sit.get(f"{side}Timeouts")
        if left is not None:
            timeouts[sides[side].abbr] = int(left)
    last = sit.get("lastPlay") or {}
    drive = last.get("drive") or {}
    if str((last.get("team") or {}).get("id", "")) != str(sit.get("possession", "")):
        drive = {}                    # the ball just changed hands: that drive was the other team's
    start_text = (drive.get("start") or {}).get("text", "")
    drive_start = _yards_to_goal(start_text, offense.abbr if offense else "") if start_text else None
    prob = (last.get("probability") or {}).get("homeWinPercentage")
    return LiveGame(
        id=event["id"],
        state=status.get("type", {}).get("state", "pre"),
        period=int(status.get("period") or 0),
        clock=status.get("displayClock", ""),
        away=sides["away"],
        home=sides["home"],
        possession=offense.abbr if offense else "",
        down_text=sit.get("shortDownDistanceText", ""),
        yards_to_goal=ytg if ytg is not None else (20 if sit.get("isRedZone") else 0),
        distance=int(sit.get("distance") or 0),
        red_zone=bool(sit.get("isRedZone")),
        detail=status.get("type", {}).get("shortDetail", ""),
        start=datetime.fromisoformat(event["date"].replace("Z", "+00:00")) if event.get("date") else None,
        timeouts=timeouts,
        ball_on=sit.get("possessionText", ""),
        last_play=last.get("text", ""),
        drive_start=drive_start,
        drive_text=drive.get("description", ""),
        home_win=float(prob) if prob is not None else None,
    )


def scoreboard(sport: str, league: str) -> list[LiveGame]:
    """Today's games for the whole league, including live field position."""
    data = _get(f"{BASE}/{sport}/{league}/scoreboard")
    return [g for g in (_live_game(e) for e in data.get("events", [])) if g]


# -- league scoreboard (rankings, records, logos) ---------------------------------

@dataclass
class ScoreTeam:
    id: str
    abbr: str
    logo_url: str
    color: str            # hex, e.g. "da291c"
    rank: int | None      # AP / CFP rank, None when unranked
    record: str           # e.g. "10-1"
    score: str
    winner: bool


@dataclass
class ScoreGame:
    id: str
    start: datetime
    time_valid: bool
    state: str            # "pre", "in" or "post"
    detail: str           # e.g. "Final", "Q3 5:12", "11/27 - 12:00 PM EST"
    away: ScoreTeam
    home: ScoreTeam
    broadcast: str = ""

    @property
    def best_rank(self) -> int:
        return min(r for r in (self.away.rank, self.home.rank, 99) if r)


def _score_game(event: dict) -> ScoreGame | None:
    """One scoreboard event -> a ScoreGame (teams with logos, records, ranks), or None."""
    comp = event["competitions"][0]
    sides = {}
    for c in comp["competitors"]:
        t = c["team"]
        rank = (c.get("curatedRank") or {}).get("current")
        records = c.get("records") or []
        sides[c.get("homeAway", "")] = ScoreTeam(
            id=str(t.get("id", "")),
            abbr=t.get("abbreviation", "?"),
            logo_url=t.get("logo", ""),
            color=t.get("color", ""),
            rank=rank if rank and rank <= 25 else None,
            record=records[0].get("summary", "") if records else "",
            score=_score(c.get("score")),
            winner=bool(c.get("winner")),
        )
    if "home" not in sides or "away" not in sides:
        return None
    status = comp.get("status") or event.get("status", {})
    broadcasts = comp.get("broadcasts") or []
    return ScoreGame(
        id=event["id"],
        start=datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
        time_valid=bool(event.get("timeValid", comp.get("timeValid", True))),
        state=status.get("type", {}).get("state", "pre"),
        detail=status.get("type", {}).get("shortDetail", ""),
        away=sides["away"],
        home=sides["home"],
        broadcast=(broadcasts[0].get("names") or [""])[0] if broadcasts else "",
    )


def scoreboard_games(sport: str, league: str) -> list[ScoreGame]:
    """This week's games from a league scoreboard (for college football: the
    games involving Top 25 teams), with rankings, records and logos."""
    data = _get(f"{BASE}/{sport}/{league}/scoreboard")
    return [g for g in (_score_game(e) for e in data.get("events", [])) if g]


def scoreboard_full(sport: str, league: str) -> list[tuple[ScoreGame, LiveGame]]:
    """Both views of every game, from one download: teams (logos, records) and the field."""
    data = _get(f"{BASE}/{sport}/{league}/scoreboard")
    out = []
    for e in data.get("events", []):
        a, b = _score_game(e), _live_game(e)
        if a and b:
            out.append((a, b))
    return out


def league_teams(sport: str, league: str) -> dict[str, TeamInfo]:
    """Abbreviation -> colors and logo for every team in a league."""
    data = _get(f"{BASE}/{sport}/{league}/teams")
    out = {}
    for entry in data["sports"][0]["leagues"][0]["teams"]:
        t = entry["team"]
        logos = t.get("logos", [])
        dark = next((l["href"] for l in logos if l.get("rel") == ["full", "dark"]), "")
        default = next((l["href"] for l in logos if "default" in l.get("rel", [])), "")
        out[t["abbreviation"]] = TeamInfo(
            primary=t.get("color", ""),
            alternate=t.get("alternateColor", ""),
            logo_urls=tuple(u for u in (dark, default) if u),
            id=str(t.get("id", "")),
        )
    return out


# -- game preview: win probability, betting odds, injuries -------------------

@dataclass
class Odds:
    provider: str        # e.g. "DraftKings"
    details: str         # e.g. "LAR -2.5"
    over_under: float | None
    moneyline: dict[str, int]   # abbreviation -> moneyline, e.g. {"GB": 117, "LAR": -138}


@dataclass
class Injury:
    name: str            # last name
    position: str
    status: str          # "Out", "Doubtful", "Questionable"
    detail: str          # body part, e.g. "Ankle"


INJURY_ORDER = {"Out": 0, "Doubtful": 1, "Questionable": 2}


@dataclass
class Preview:
    win_prob: dict[str, float]          # abbreviation -> percent
    odds: Odds | None
    injuries: dict[str, list[Injury]]   # abbreviation -> game-status injuries, worst first


def game_preview(sport: str, league: str, event_id: str) -> Preview:
    data = _get(f"{BASE}/{sport}/{league}/summary?event={event_id}")

    competitors = data.get("header", {}).get("competitions", [{}])[0].get("competitors", [])
    abbr_by_id = {str(c["team"]["id"]): c["team"]["abbreviation"] for c in competitors}
    abbr_by_side = {c.get("homeAway"): c["team"]["abbreviation"] for c in competitors}

    win_prob = {}
    predictor = data.get("predictor") or {}
    for side in ("homeTeam", "awayTeam"):
        t = predictor.get(side) or {}
        abbr = abbr_by_id.get(str(t.get("id")))
        if abbr and t.get("gameProjection") not in (None, ""):
            win_prob[abbr] = float(t["gameProjection"])

    odds = None
    pick = (data.get("pickcenter") or [None])[0]
    if pick:
        moneyline = {}
        for side, key in (("home", "homeTeamOdds"), ("away", "awayTeamOdds")):
            ml = (pick.get(key) or {}).get("moneyLine")
            if ml is not None and side in abbr_by_side:
                moneyline[abbr_by_side[side]] = int(ml)
        odds = Odds(
            provider=(pick.get("provider") or {}).get("name", ""),
            details=pick.get("details", ""),
            over_under=pick.get("overUnder"),
            moneyline=moneyline,
        )

    injuries: dict[str, list[Injury]] = {}
    for team in data.get("injuries", []):
        abbr = team.get("team", {}).get("abbreviation", "")
        items = []
        for i in team.get("injuries", []):
            status = i.get("status", "")
            if status not in INJURY_ORDER:
                continue  # skip injured reserve etc.: those players were already out
            a = i.get("athlete", {})
            items.append(Injury(
                name=a.get("lastName") or re.sub(r"^\w+\.\s*", "", a.get("shortName", "")),
                position=(a.get("position") or {}).get("abbreviation", ""),
                status=status,
                detail=(i.get("details") or {}).get("type", ""),
            ))
        injuries[abbr] = sorted(items, key=lambda x: INJURY_ORDER[x.status])
    return Preview(win_prob, odds, injuries)


# -- news ----------------------------------------------------------------------

@dataclass
class Article:
    headline: str
    published: datetime
    athletes: list[str]   # players the story is tagged with
    author: str = ""
    summary: str = ""


def team_news(sport: str, league: str, team: str, team_id: str, limit: int = 6,
              max_age_hours: float = 24) -> list[Article]:
    """Recent breaking news about one team: injuries, roster moves, coach updates.

    Only ESPN "HeadlineNews" items count: features, retrospectives, videos,
    betting columns and league-wide roundups are skipped.
    """
    data = _get(f"{BASE}/{sport}/{league}/news?team={team}&limit=50")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    out = []
    for a in data.get("articles", []):
        if a.get("type") != "HeadlineNews":
            continue
        cats = a.get("categories", [])
        team_ids = {str(c.get("teamId")) for c in cats if c.get("type") == "team"}
        if team_id not in team_ids or len(team_ids) > 3:
            continue
        published = datetime.fromisoformat(a.get("published", "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
        if published < cutoff:
            continue
        out.append(Article(
            headline=a.get("headline", ""),
            published=published,
            athletes=[c.get("description", "") for c in cats if c.get("type") == "athlete"],
            author=a.get("byline") or "",
            summary=a.get("description") or "",
        ))
    out.sort(key=lambda x: x.published, reverse=True)
    return out[:limit]


# -- playoff picture -------------------------------------------------------------

@dataclass
class PlayoffTeam:
    abbr: str
    seed: int
    record: str
    division: str        # e.g. "NFC North"
    playoff_pct: float | None   # ESPN FPI chance to make the playoffs
    division_pct: float | None  # ESPN FPI chance to win the division


def playoff_picture(conference: str = "NFC") -> list[PlayoffTeam]:
    """Every team in a conference ordered by current playoff seed (1-7 are in)."""
    conf_data = _get(f"{BASE.replace('/site/v2/', '/v2/')}/football/nfl/standings?seasontype=2")
    div_data = _get(f"{BASE.replace('/site/v2/', '/v2/')}/football/nfl/standings?seasontype=2&level=3")
    fpi = _get("https://site.web.api.espn.com/apis/fitt/v3/sports/football/nfl/powerindex?region=us&lang=en")

    division_of = {}
    for conf in div_data.get("children", []):
        for div in conf.get("children", []):
            for e in div["standings"]["entries"]:
                division_of[e["team"]["abbreviation"]] = div.get("name", "")

    proj_cat = next((c for c in fpi.get("categories", []) if c.get("name") == "projections"), {})
    names = proj_cat.get("names", [])
    odds = {}
    for t in fpi.get("teams", []):
        values = next((c.get("values", []) for c in t.get("categories", []) if c.get("name") == "projections"), [])
        by_name = dict(zip(names, values))
        odds[t["team"]["abbreviation"]] = (by_name.get("probmakeplayoffs"), by_name.get("probwindiv"))

    conf = next(c for c in conf_data["children"] if c.get("abbreviation") == conference)
    teams = []
    for e in conf["standings"]["entries"]:
        stats = {s.get("name"): s for s in e.get("stats", [])}
        abbr = e["team"]["abbreviation"]
        seed = stats.get("playoffSeed", {}).get("value")
        teams.append(PlayoffTeam(
            abbr=abbr,
            seed=int(seed) if seed else 99,
            record=stats.get("overall", {}).get("displayValue", ""),
            division=division_of.get(abbr, ""),
            playoff_pct=odds.get(abbr, (None, None))[0],
            division_pct=odds.get(abbr, (None, None))[1],
        ))
    return sorted(teams, key=lambda t: t.seed)


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ledmatrix ticker)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


# -- tennis ----------------------------------------------------------------------------

@dataclass
class TennisPlayer:
    name: str            # last name, e.g. "Sinner" (doubles: "Sinner / Bolelli")
    country: str         # e.g. "Italy"
    flag_url: str
    sets: list[str]      # games per set, e.g. ["6", "3", "7"] (a tiebreak as "7(5)" is kept short: "7")
    winner: bool
    seed: str = ""
    athlete_id: str = ""     # ESPN's player id ("" for doubles teams)

    @property
    def headshot_url(self) -> str:
        if not self.athlete_id:
            return ""
        return ("https://a.espncdn.com/combiner/i?img=/i/headshots/tennis/players/full/"
                f"{self.athlete_id}.png&w=200&h=146")


@dataclass
class TennisMatch:
    id: str
    tournament: str      # e.g. "Australian Open"
    major: bool          # a Grand Slam (or another event ESPN marks as major)
    tour: str            # "ATP" or "WTA"
    draw: str            # e.g. "Men's Singles"
    round: str           # e.g. "Quarterfinal"
    state: str           # "pre", "in" or "post"
    detail: str          # e.g. "Final", "3rd Set", "Fri 3:00 AM"
    start: datetime
    players: list[TennisPlayer]


def _tennis_name(c: dict) -> tuple[str, str, str, str]:
    """(last name, country, flag image, player id)."""
    a = c.get("athlete")
    if a:
        flag = a.get("flag") or {}
        last = (a.get("shortName") or a.get("displayName") or "?").split(". ", 1)[-1]
        link = next((l.get("href", "") for l in a.get("links") or [] if "/id/" in l.get("href", "")), "")
        m = re.search(r"/id/(\d+)", link)
        return last, flag.get("alt", ""), flag.get("href", ""), m.group(1) if m else ""
    roster = c.get("roster") or {}
    names = [x.get("lastName") or (x.get("shortName") or x.get("displayName") or "?").split(". ", 1)[-1]
             for x in roster.get("athletes", [])]
    return " / ".join(names) or roster.get("shortDisplayName", "?"), "", "", ""


def tennis_matches(tour: str = "atp", dates: str = "") -> list[TennisMatch]:
    """Every match on ESPN's tennis scoreboard for a tour (atp or wta): today's, live and
    recent ones of the events going on now."""
    url = f"{BASE}/tennis/{tour}/scoreboard" + (f"?dates={dates}" if dates else "")
    data = _get(url)
    out = []
    for event in data.get("events", []):
        for group in event.get("groupings") or []:
            draw = (group.get("grouping") or {}).get("displayName", "")
            for comp in group.get("competitions", []):
                status = (comp.get("status") or {}).get("type", {})
                players = []
                for c in sorted(comp.get("competitors", []), key=lambda c: c.get("order", 0)):
                    name, country, flag, pid = _tennis_name(c)
                    sets = [str(int(ls.get("value", 0))) for ls in c.get("linescores", [])]
                    players.append(TennisPlayer(name, country, flag, sets, bool(c.get("winner")),
                                                str((c.get("curatedRank") or {}).get("current") or ""), pid))
                if len(players) != 2:
                    continue
                out.append(TennisMatch(
                    id=str(comp.get("id", "")),
                    tournament=event.get("shortName") or event.get("name", ""),
                    major=bool(event.get("major")),
                    tour=tour.upper(),
                    draw=draw,
                    round=(comp.get("round") or {}).get("displayName", ""),
                    state=status.get("state", "pre"),
                    detail=status.get("shortDetail", ""),
                    start=datetime.fromisoformat((comp.get("date") or comp.get("startDate") or
                                                  event.get("date", "1970-01-01T00:00Z")).replace("Z", "+00:00")),
                    players=players,
                ))
    return out
