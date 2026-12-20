"""Tennis scores from the big events (the Grand Slams by default, or every ATP and WTA
event ESPN covers): live matches first, then upcoming ones, then the latest results.

    AUSTRALIAN |  [face][face]  SINNER   6 3 7   QF     |  [face][face]  SABALENKA  6 6   SF
    OPEN       |  [flag][flag]  ALCARAZ  4 6 6   LIVE   |  [flag][flag]  GAUFF      3 2   FINAL

Each match starts with both players' headshots, a little flag in the corner of each
(a big flag instead for players ESPN has no photo of).

Hidden when nothing's on.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from ...canvas import Canvas, Color
from ...fonts import FONT_MEDIUM, FONT_TEXT, TWO_LINES
from ...logos import HeadshotStore, ImageStore, draw_logo
from ...sources import espn
from ..base import Screen

WHITE: Color = (235, 235, 235)
LABEL: Color = (150, 150, 150)
LOSER: Color = (120, 120, 120)
LIVE: Color = (255, 70, 70)
TENNIS_BALL: Color = (200, 255, 60)
DIVIDER: Color = (55, 55, 65)
FLAG = 12
FACE = 30
SET_GAP = 7


def short_round(name: str) -> str:
    n = name.lower()
    if "qualifying" in n:
        m = re.search(r"(\d)", n)
        return f"Q{m.group(1)}" if m else "Q"
    for word, short in (("semifinal", "SF"), ("quarterfinal", "QF"), ("final", "F")):
        if word in n:
            return short
    m = re.search(r"round of (\d+)", n)
    if m:
        return f"R{m.group(1)}"
    m = re.search(r"(\d)", n)
    return f"R{m.group(1)}" if m else name.upper()[:6]


class TennisScreen(Screen):
    refresh_interval = 900.0   # every 15 min; every 2 min while a match is live

    def __init__(self, majors_only: bool = True, doubles: bool = False, max_matches: int = 12,
                 headshots: bool = True):
        self.majors_only = majors_only
        self.doubles = doubles
        self.max_matches = max_matches
        self.show_faces = headshots
        self.groups: list[tuple[str, list[espn.TennisMatch]]] | None = None
        self.flags = ImageStore("logos/flags", FLAG, "flag")
        self.big_flags = ImageStore("logos/flags", FACE, "flag")
        self.faces = HeadshotStore("tennis", FACE)
        self.no_face: set[str] = set()     # players ESPN has no photo of

    def update_data(self) -> None:
        matches: list[espn.TennisMatch] = []
        for tour in ("atp", "wta"):
            try:
                matches += espn.tennis_matches(tour)
            except Exception:
                if tour == "atp":
                    raise
        now = datetime.now(timezone.utc)
        keep, seen = [], set()
        for m in matches:
            if m.id in seen:              # a Grand Slam is on both tours' scoreboards
                continue
            seen.add(m.id)
            if self.majors_only and not m.major:
                continue
            if not self.doubles and "singles" not in m.draw.lower():
                continue
            if m.state == "post" and now - m.start > timedelta(hours=30):
                continue
            if m.state == "pre" and m.start - now > timedelta(hours=30):
                continue
            keep.append(m)
        order = {"in": 0, "pre": 1, "post": 2}
        keep.sort(key=lambda m: (order.get(m.state, 3),
                                 m.start.timestamp() if m.state != "post" else -m.start.timestamp()))
        keep = keep[:self.max_matches]
        for m in keep:
            for p in m.players:
                key = p.country or p.flag_url
                if p.flag_url:
                    try:
                        self.flags.ensure({key: [p.flag_url]})
                    except Exception:
                        pass
                if self.show_faces and p.athlete_id and p.athlete_id not in self.no_face:
                    try:
                        self.faces.ensure({p.athlete_id: [p.headshot_url]})
                    except Exception:
                        self.no_face.add(p.athlete_id)   # no photo: a big flag instead
                if self.show_faces and p.flag_url and not self.faces.get(p.athlete_id):
                    try:
                        self.big_flags.ensure({key: [p.flag_url]})
                    except Exception:
                        pass
        groups: dict[str, list[espn.TennisMatch]] = {}
        for m in keep:
            groups.setdefault(m.tournament, []).append(m)
        self.groups = list(groups.items())
        self.refresh_interval = 120.0 if any(m.state == "in" for m in keep) else 900.0

    # -- drawing -------------------------------------------------------------------------

    def draw(self, canvas: Canvas) -> int:
        if self.groups is None:
            return self.draw_status(canvas, "TENNIS")
        if not self.groups:
            return 0
        x = 0
        now = datetime.now().astimezone()
        for name, matches in self.groups:
            if x:
                x += 16
            words = name.upper().split()
            half = (len(words) + 1) // 2
            top, bottom = " ".join(words[:half]), " ".join(words[half:])
            x += max(canvas.draw_text(top, x, TWO_LINES[0], TENNIS_BALL),
                     canvas.draw_text(bottom or "TENNIS", x, TWO_LINES[1], LABEL))
            for m in matches:
                x = self._match(canvas, m, self._divider(canvas, x), now)
        return x

    @staticmethod
    def _divider(canvas: Canvas, x: int) -> int:
        x += 9
        for y in range(2, canvas.height - 2):
            canvas.set_pixel(x, y, DIVIDER)
        return x + 10

    def _faces(self, canvas: Canvas, m: espn.TennisMatch, x: int) -> int:
        """Both players' headshots side by side, each with its flag in the bottom corner."""
        drawn = False
        for p in m.players:
            key = p.country or p.flag_url
            face = self.faces.get(p.athlete_id) if p.athlete_id else None
            if face:
                draw_logo(canvas, face, x, 1)
                flag = self.flags.get(key)
                rows = [r for r in flag or [] if any(c is not None for c in r)]   # trim the padding
                if rows:
                    draw_logo(canvas, rows, x + FACE - len(rows[0]), 31 - len(rows))
                drawn = True
            else:
                big = self.big_flags.get(key)
                if big:
                    draw_logo(canvas, big, x, 1)
                    drawn = True
            x += FACE + 3
        return x + 5 if drawn else x - 2 * (FACE + 3)

    def _match(self, canvas: Canvas, m: espn.TennisMatch, left: int, now: datetime) -> int:
        x = left
        if self.show_faces:
            x = self._faces(canvas, m, x)
            flags = [None, None]
        else:
            flags = [self.flags.get(p.country or p.flag_url) for p in m.players]
        if any(flags):
            for f, y in zip(flags, TWO_LINES):
                if f:
                    draw_logo(canvas, f, x, y + FONT_TEXT.cap_top + (FONT_TEXT.cap_height - len(f)) // 2)
            x += FLAG + 4
        done = m.state == "post"
        names_w = 0
        for p, y in zip(m.players, TWO_LINES):
            color = LOSER if done and not p.winner else WHITE
            names_w = max(names_w, canvas.draw_text(p.name.upper(), x, y, color))
        x += names_w + 8
        sets = max(len(p.sets) for p in m.players)
        for k in range(sets):
            col_w = max(FONT_TEXT.text_width(p.sets[k]) if k < len(p.sets) else 0 for p in m.players)
            for p, y in zip(m.players, TWO_LINES):
                if k < len(p.sets):
                    mine, theirs = int(p.sets[k]), max(int(q.sets[k]) for q in m.players if k < len(q.sets))
                    color = WHITE if mine == theirs and mine >= 6 else (LABEL if done else (210, 210, 210))
                    if done and not p.winner:
                        color = LOSER
                    canvas.draw_text(p.sets[k], x + col_w - FONT_TEXT.text_width(p.sets[k]), y, color)
            x += col_w + SET_GAP
        x += 2
        top = short_round(m.round)
        if m.state == "in":
            bottom, color = "LIVE", LIVE
        elif done:
            bottom, color = "FINAL", LABEL
        else:
            local = m.start.astimezone()
            day = "" if local.date() == now.date() else f"{local:%a} ".upper()
            bottom, color = f"{day}{local.hour % 12 or 12}:{local:%M}{'AM' if local.hour < 12 else 'PM'}", WHITE
        return x + max(canvas.draw_text(top, x, TWO_LINES[0], LABEL, FONT_TEXT),
                       canvas.draw_text(bottom, x, TWO_LINES[1], color, FONT_TEXT))
